#!/usr/bin/env python3
import argparse
import json
import os
import re
import select
import sys
import termios
import textwrap
import threading
import time
import tty
from dataclasses import dataclass
from typing import Iterable, List, Tuple, Optional
import requests
import dotenv

current_dir = os.path.dirname(os.path.abspath(__file__))
dotenv.load_dotenv(os.path.join(current_dir, ".env"))


IGNORE_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    "venv",
    ".venv",
    ".mypy_cache",
    ".pytest_cache",
    ".idea",
    ".vscode",
}

DEFAULT_EXTS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".java",
    ".go",
    ".rs",
    ".cpp",
    ".c",
    ".h",
    ".hpp",
    ".cs",
    ".rb",
    ".php",
    ".kt",
    ".swift",
    ".scala",
    ".sql",
    ".sh",
    ".yaml",
    ".yml",
    ".toml",
    ".json",
    ".md",
}


@dataclass
class Snippet:
    path: str
    start_line: int
    end_line: int
    content: str
    score: int


def iter_files(root: str, exts: Iterable[str]) -> Iterable[str]:
    exts = {e.lower() for e in exts}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames if d not in IGNORE_DIRS and not d.startswith(".")
        ]
        for filename in filenames:
            _, ext = os.path.splitext(filename)
            if exts and ext.lower() not in exts:
                continue
            yield os.path.join(dirpath, filename)


def extract_snippets(
    root: str,
    query: str,
    exts: Iterable[str],
    max_files: int,
    max_snippets: int,
    context_lines: int,
    case_sensitive: bool,
) -> List[Snippet]:
    keywords = [k for k in query.split() if k.strip()]
    if not keywords:
        return []

    flags = 0 if case_sensitive else re.IGNORECASE
    patterns = [re.compile(re.escape(k), flags=flags) for k in keywords]

    snippets: List[Snippet] = []
    file_count = 0

    for path in iter_files(root, exts):
        if file_count >= max_files:
            break
        file_count += 1
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
        except (OSError, UnicodeError):
            continue

        for idx, line in enumerate(lines):
            matches = sum(1 for p in patterns if p.search(line))
            if matches == 0:
                continue
            start = max(0, idx - context_lines)
            end = min(len(lines), idx + context_lines + 1)
            content = "".join(lines[start:end]).rstrip("\n")
            snippets.append(
                Snippet(
                    path=os.path.relpath(path, root),
                    start_line=start + 1,
                    end_line=end,
                    content=content,
                    score=matches,
                )
            )

    snippets.sort(key=lambda s: s.score, reverse=True)
    return snippets[:max_snippets]


def build_context(snippets: List[Snippet], max_chars: int) -> str:
    parts: List[str] = []
    total = 0
    for snip in snippets:
        block = (
            f"\nFile: {snip.path}\n"
            f"Lines: {snip.start_line}-{snip.end_line}\n"
            f"```\n{snip.content}\n```\n"
        )
        if total + len(block) > max_chars:
            break
        parts.append(block)
        total += len(block)
    return "\n".join(parts).strip()


def monitor_esc_key(interrupted: list, terminal_restored: list) -> None:
    """Monitor ESC key press in background thread."""
    if not sys.stdin.isatty():
        return

    old_settings = None
    try:
        # Save terminal settings
        old_settings = termios.tcgetattr(sys.stdin)
        # Use cbreak mode instead of raw mode to minimize impact on output
        tty.setcbreak(sys.stdin.fileno())
        while not interrupted[0]:
            # Wait for input with timeout
            if select.select([sys.stdin], [], [], 0.1)[0]:
                char = sys.stdin.read(1)
                if char == "\x1b":  # ESC key
                    # Check if it's followed by more characters (like [A for arrow keys)
                    if select.select([sys.stdin], [], [], 0.1)[0]:
                        sys.stdin.read(1)  # Consume the next character
                    interrupted[0] = True
                    print("\n[Interrupted by ESC key]", file=sys.stderr)
                    break
    except KeyboardInterrupt:
        # Ctrl-C should interrupt the stream
        interrupted[0] = True
        print("\n[Interrupted by Ctrl-C]", file=sys.stderr)
    except (termios.error, OSError, ValueError):
        pass
    finally:
        # Restore terminal settings
        if old_settings is not None:
            try:
                termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
                terminal_restored[0] = True
            except (termios.error, OSError):
                pass


def call_doubao_stream(
    api_base: str,
    api_key: str,
    model: str,
    api_path: str,
    system: str,
    user: str,
    interrupted: Optional[list] = None,
    history: Optional[List[dict]] = None,
) -> str:
    """Call Doubao API with streaming output. Returns full response."""
    base = api_base.rstrip("/")
    path = api_path if api_path.startswith("/") else f"/{api_path}"
    url = f"{base}{path}"

    # Build messages array: system message, then history, then current user message
    messages = [{"role": "system", "content": system}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user})

    payload = {
        "model": model,
        "messages": messages,
        "thinking": {"type": "disabled"},
        "temperature": 0.2,
        "stream": True,
    }

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    full_content = []

    # Start ESC key monitoring thread
    esc_thread = None
    terminal_restored = [False]
    if interrupted and sys.stdin.isatty():
        esc_thread = threading.Thread(
            target=monitor_esc_key, args=(interrupted, terminal_restored), daemon=True
        )
        esc_thread.start()

    try:
        response = requests.post(
            url, json=payload, headers=headers, stream=True, timeout=60
        )
        response.raise_for_status()

        # Ensure stdout is in a clean state before streaming
        if sys.stdout.isatty():
            sys.stdout.flush()

        # Process streaming response (SSE format)
        try:
            for line in response.iter_lines():
                if interrupted and interrupted[0]:
                    break

                if not line:
                    continue

                # Parse SSE format: "data: {...}" or "data: [DONE]"
                line_str = line.decode("utf-8")
                if not line_str.startswith("data: "):
                    continue

                data_str = line_str[6:]  # Remove "data: " prefix

                if data_str.strip() == "[DONE]":
                    break

                try:
                    data = json.loads(data_str)
                    # Extract content from delta
                    if "choices" in data and len(data["choices"]) > 0:
                        delta = data["choices"][0].get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            # Write directly to stdout to avoid any formatting issues
                            sys.stdout.write(content)
                            sys.stdout.flush()
                            full_content.append(content)
                except json.JSONDecodeError:
                    continue
        except KeyboardInterrupt:
            # Handle Ctrl-C during streaming
            if interrupted:
                interrupted[0] = True
            print("\n[Interrupted by Ctrl-C]", file=sys.stderr)
            raise  # Re-raise to allow proper cleanup

    except KeyboardInterrupt:
        # Re-raise KeyboardInterrupt to allow main loop to handle it
        raise
    except requests.exceptions.RequestException as e:
        print(f"\n[API Error: {e}]", file=sys.stderr)
        return ""
    finally:
        # Stop ESC monitoring thread and wait for terminal to be restored
        if interrupted:
            interrupted[0] = True
        if esc_thread and esc_thread.is_alive():
            # Wait a bit for thread to restore terminal
            for _ in range(50):  # Wait up to 5 seconds
                if terminal_restored[0]:
                    break
                time.sleep(0.1)

    # Ensure new line after streaming output
    print()  # New line after streaming
    
    return "".join(full_content)


def build_user_prompt(question: str, context: str) -> str:
    if context:
        return (
            f"Question:\n{question}\n\n"
            f"Relevant code snippets (with file and line ranges):\n{context}\n\n"
            "Answer based on the snippets. If the answer is not present, say what is missing."
        )
    return f"Question:\n{question}\n\nNo relevant snippets were found. Explain what to search for."


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Chat with a local code directory using Doubao."
    )
    parser.add_argument(
        "question",
        nargs="?",
        help="Question to ask. If omitted, starts interactive mode.",
    )
    parser.add_argument("--path", default=".", help="Root directory to search.")
    parser.add_argument(
        "--ext", action="append", help="File extension to include (repeatable)."
    )
    parser.add_argument(
        "--max-files", type=int, default=2000, help="Max files to scan."
    )
    parser.add_argument(
        "--max-snippets", type=int, default=12, help="Max snippets to include."
    )
    parser.add_argument(
        "--context-lines", type=int, default=4, help="Context lines around matches."
    )
    parser.add_argument(
        "--max-context-chars", type=int, default=12000, help="Max chars of snippets."
    )
    parser.add_argument(
        "--case-sensitive", action="store_true", help="Use case-sensitive matching."
    )
    parser.add_argument(
        "--api-path", default=os.getenv("DOUBAO_API_PATH", "/chat/completions")
    )
    return parser.parse_args()


def require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        print(f"Missing required env var: {name}", file=sys.stderr)
        sys.exit(2)
    return value


def main() -> int:
    args = parse_args()
    root = os.path.abspath(args.path)
    exts = args.ext if args.ext else sorted(DEFAULT_EXTS)
    api_base = require_env("DOUBAO_API_BASE")
    api_key = require_env("DOUBAO_API_KEY")
    model = require_env("DOUBAO_MODEL")

    system_prompt = (
        "You are a codebase assistant. Use the provided snippets to answer. "
        "Cite file paths and line ranges when possible. Be concise."
    )

    interrupted = [False]  # Use list to allow modification in nested function
    conversation_history: List[dict] = []  # Store conversation history
    MAX_ROUNDS = 50  # Maximum number of conversation rounds to keep

    def handle_question(question: str) -> None:
        nonlocal conversation_history
        interrupted[0] = False  # Reset interrupt flag
        try:
            snippets = extract_snippets(
                root=root,
                query=question,
                exts=exts,
                max_files=args.max_files,
                max_snippets=args.max_snippets,
                context_lines=args.context_lines,
                case_sensitive=args.case_sensitive,
            )
            context = build_context(snippets, args.max_context_chars)
            user_prompt = build_user_prompt(question, context)
            
            # Call API with history
            response = call_doubao_stream(
                api_base,
                api_key,
                model,
                args.api_path,
                system_prompt,
                user_prompt,
                interrupted,
                conversation_history,
            )
            
            # Add user message and assistant response to history
            if response:  # Only add if we got a response
                conversation_history.append({"role": "user", "content": user_prompt})
                conversation_history.append({"role": "assistant", "content": response})
                
                # Limit history to MAX_ROUNDS (each round = 1 user + 1 assistant message)
                # Keep the most recent MAX_ROUNDS * 2 messages
                if len(conversation_history) > MAX_ROUNDS * 2:
                    conversation_history = conversation_history[-MAX_ROUNDS * 2:]
        except KeyboardInterrupt:
            # Re-raise to allow main loop to handle it
            raise

    # ws: 如果是带问题的
    if args.question:
        try:
            handle_question(args.question)
        except KeyboardInterrupt:
            print("\n[Interrupted]", file=sys.stderr)
            return 130  # Standard exit code for Ctrl-C
        return 0

    print("Chat mode. Type 'exit' to quit. Press Ctrl-C to interrupt streaming.")
    while True:
        try:
            question = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question.lower() in {"exit", "quit"}:
            break
        try:
            handle_question(question)
        except KeyboardInterrupt:
            print("\n[Interrupted]", file=sys.stderr)
            # Continue to next question instead of exiting
            continue
    return 0


if __name__ == "__main__":
    sys.exit(main())
