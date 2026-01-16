#!/usr/bin/env python3
import argparse
import ast
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple
from collections import defaultdict
import requests
import dotenv

current_dir = os.path.dirname(os.path.abspath(__file__))
dotenv.load_dotenv(os.path.join(current_dir, ".env"))


# Reuse constants from chatcode.py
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
class CodeSnippet:
    """Represents a code snippet with metadata."""
    path: str
    language: str
    start_line: int
    end_line: int
    content: str
    function_name: Optional[str] = None
    class_name: Optional[str] = None
    docstring: Optional[str] = None
    imports: List[str] = field(default_factory=list)
    complexity: int = 0
    code_hash: str = ""


def iter_files(root: str, exts: Set[str]) -> List[str]:
    """Iterate through code files in the directory."""
    exts_lower = {e.lower() for e in exts}
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS and not d.startswith(".")]
        for filename in filenames:
            _, ext = os.path.splitext(filename)
            if exts_lower and ext.lower() not in exts_lower:
                continue
            files.append(os.path.join(dirpath, filename))
    return files


def calculate_complexity(code: str) -> int:
    """Calculate simple cyclomatic complexity based on control flow keywords."""
    keywords = ['if', 'elif', 'else', 'for', 'while', 'except', 'case', 'switch', '&&', '||']
    count = 1  # Base complexity
    for keyword in keywords:
        count += len(re.findall(rf'\b{keyword}\b', code))
    return count


class ParentTracker(ast.NodeVisitor):
    """AST visitor that tracks parent nodes."""
    def __init__(self):
        self.parents = {}
    
    def visit(self, node):
        for child in ast.iter_child_nodes(node):
            self.parents[child] = node
            self.visit(child)


def extract_python_functions(file_path: str, content: str) -> List[CodeSnippet]:
    """Extract functions and classes from Python code using AST."""
    snippets = []
    try:
        tree = ast.parse(content, filename=file_path)
    except (SyntaxError, ValueError):
        return snippets

    # Track parent nodes
    tracker = ParentTracker()
    tracker.visit(tree)

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import):
                imports.extend([alias.name for alias in node.names])
            else:
                imports.append(node.module or "")

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            start_line = node.lineno
            end_line = node.end_lineno or start_line
            func_code = "\n".join(content.split("\n")[start_line - 1:end_line])
            
            docstring = ast.get_docstring(node)
            complexity = calculate_complexity(func_code)
            code_hash = hashlib.md5(func_code.encode()).hexdigest()
            
            # Find parent class
            class_name = None
            parent = tracker.parents.get(node)
            while parent:
                if isinstance(parent, ast.ClassDef):
                    class_name = parent.name
                    break
                parent = tracker.parents.get(parent)
            
            snippets.append(CodeSnippet(
                path=file_path,
                language="python",
                start_line=start_line,
                end_line=end_line,
                content=func_code,
                function_name=node.name,
                class_name=class_name,
                docstring=docstring,
                imports=imports.copy(),
                complexity=complexity,
                code_hash=code_hash,
            ))
        elif isinstance(node, ast.ClassDef):
            start_line = node.lineno
            end_line = node.end_lineno or start_line
            class_code = "\n".join(content.split("\n")[start_line - 1:end_line])
            
            docstring = ast.get_docstring(node)
            complexity = calculate_complexity(class_code)
            code_hash = hashlib.md5(class_code.encode()).hexdigest()
            
            snippets.append(CodeSnippet(
                path=file_path,
                language="python",
                start_line=start_line,
                end_line=end_line,
                content=class_code,
                class_name=node.name,
                docstring=docstring,
                imports=imports.copy(),
                complexity=complexity,
                code_hash=code_hash,
            ))

    return snippets


def extract_simple_functions(file_path: str, content: str, language: str) -> List[CodeSnippet]:
    """Extract functions using regex patterns for non-Python languages."""
    snippets = []
    lines = content.split("\n")
    
    # Pattern for function definitions (simplified)
    if language in ["javascript", "typescript"]:
        pattern = r'^\s*(?:export\s+)?(?:async\s+)?function\s+(\w+)|^\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?\(|^\s*(\w+)\s*:\s*(?:async\s+)?\(|^\s*class\s+(\w+)|^\s*export\s+class\s+(\w+)'
    elif language in ["java", "cpp", "c"]:
        pattern = r'^\s*(?:public|private|protected)?\s*(?:static)?\s*\w+\s+(\w+)\s*\(|^\s*class\s+(\w+)|^\s*public\s+class\s+(\w+)'
    elif language == "go":
        pattern = r'^\s*func\s+(\w+)|^\s*type\s+(\w+)\s+struct|^\s*type\s+(\w+)\s+interface'
    else:
        pattern = r'^\s*def\s+(\w+)|^\s*class\s+(\w+)'
    
    func_pattern = re.compile(pattern)
    brace_count = 0
    start_line = None
    func_name = None
    
    for idx, line in enumerate(lines, 1):
        match = func_pattern.search(line)
        if match:
            if start_line is not None:
                # Save previous function
                end_line = idx - 1
                func_code = "\n".join(lines[start_line - 1:end_line])
                if func_code.strip():
                    code_hash = hashlib.md5(func_code.encode()).hexdigest()
                    snippets.append(CodeSnippet(
                        path=file_path,
                        language=language,
                        start_line=start_line,
                        end_line=end_line,
                        content=func_code,
                        function_name=func_name,
                        complexity=calculate_complexity(func_code),
                        code_hash=code_hash,
                    ))
            
            func_name = next((g for g in match.groups() if g), None)
            start_line = idx
            brace_count = line.count("{") - line.count("}")
        elif start_line is not None:
            brace_count += line.count("{") - line.count("}")
            if brace_count == 0 and line.strip():
                # Function ended
                end_line = idx
                func_code = "\n".join(lines[start_line - 1:end_line])
                if func_code.strip():
                    code_hash = hashlib.md5(func_code.encode()).hexdigest()
                    snippets.append(CodeSnippet(
                        path=file_path,
                        language=language,
                        start_line=start_line,
                        end_line=end_line,
                        content=func_code,
                        function_name=func_name,
                        complexity=calculate_complexity(func_code),
                        code_hash=code_hash,
                    ))
                start_line = None
                func_name = None
    
    # Handle last function if file ends without closing
    if start_line is not None:
        end_line = len(lines)
        func_code = "\n".join(lines[start_line - 1:end_line])
        if func_code.strip():
            code_hash = hashlib.md5(func_code.encode()).hexdigest()
            snippets.append(CodeSnippet(
                path=file_path,
                language=language,
                start_line=start_line,
                end_line=end_line,
                content=func_code,
                function_name=func_name,
                complexity=calculate_complexity(func_code),
                code_hash=code_hash,
            ))
    
    return snippets


def detect_language(file_path: str) -> str:
    """Detect programming language from file extension."""
    _, ext = os.path.splitext(file_path)
    ext = ext.lower()
    
    lang_map = {
        ".py": "python",
        ".js": "javascript",
        ".jsx": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".java": "java",
        ".go": "go",
        ".rs": "rust",
        ".cpp": "cpp",
        ".c": "c",
        ".h": "c",
        ".hpp": "cpp",
        ".cs": "csharp",
        ".rb": "ruby",
        ".php": "php",
        ".kt": "kotlin",
        ".swift": "swift",
        ".scala": "scala",
    }
    return lang_map.get(ext, "unknown")


def analyze_code_directory(root: str, exts: Set[str], min_complexity: int = 0) -> List[CodeSnippet]:
    """Analyze code directory and extract code snippets."""
    all_snippets = []
    files = iter_files(root, exts)
    
    print(f"Analyzing {len(files)} files...", file=sys.stderr)
    
    for file_idx, file_path in enumerate(files, 1):
        rel_path = os.path.relpath(file_path, root)
        print(f"  [{file_idx}/{len(files)}] Processing: {rel_path}", file=sys.stderr, end="", flush=True)
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except (OSError, UnicodeError) as e:
            print(f" ✗ Error reading file: {e}", file=sys.stderr)
            continue
        
        language = detect_language(file_path)
        
        if language == "python":
            snippets = extract_python_functions(file_path, content)
        else:
            snippets = extract_simple_functions(file_path, content, language)
        
        # Filter by complexity and update paths
        file_snippets = 0
        for snippet in snippets:
            snippet.path = rel_path
            if snippet.complexity >= min_complexity:
                all_snippets.append(snippet)
                file_snippets += 1
        
        print(f" ✓ Found {file_snippets} snippet(s)", file=sys.stderr)
    
    print(f"\nExtracted {len(all_snippets)} code snippets total", file=sys.stderr)
    return all_snippets


def call_doubao(api_base: str, api_key: str, model: str, api_path: str, system: str, user: str) -> str:
    """Call Doubao API and return response."""
    base = api_base.rstrip("/")
    path = api_path if api_path.startswith("/") else f"/{api_path}"
    url = f"{base}{path}"

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "thinking": {"type": "disabled"},
        "temperature": 0.7,
    }

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=120)
        response.raise_for_status()
        data = response.json()
        
        # Extract content from response
        if "choices" in data and len(data["choices"]) > 0:
            if "message" in data["choices"][0]:
                return data["choices"][0]["message"]["content"].strip()
            elif "delta" in data["choices"][0]:
                # Handle streaming response format
                return data["choices"][0]["delta"].get("content", "").strip()
        
        print(f"  ⚠ Warning: Unexpected response format", file=sys.stderr)
        return ""
    except requests.exceptions.Timeout:
        print(f"  ✗ Timeout after 120s", file=sys.stderr)
        return ""
    except requests.exceptions.HTTPError as e:
        print(f"  ✗ HTTP {e.response.status_code}: {e.response.text[:200]}", file=sys.stderr)
        return ""
    except (KeyError, IndexError, TypeError) as e:
        print(f"  ✗ Parse error: {e}", file=sys.stderr)
        return ""
    except requests.exceptions.RequestException as e:
        print(f"  ✗ Request error: {e}", file=sys.stderr)
        return ""


def generate_explanation_task(snippet: CodeSnippet) -> Tuple[str, str, str]:
    """Generate code explanation task."""
    instruction = "Explain what this code does"
    input_text = f"File: {snippet.path}\nLines: {snippet.start_line}-{snippet.end_line}\n\n```{snippet.language}\n{snippet.content}\n```"
    
    prompt = f"""Generate a clear explanation of what this code does. Be specific about:
- What the function/class does
- Key logic and flow
- Input/output behavior
- Any important patterns or conventions used

Code:
```{snippet.language}
{snippet.content}
```

Provide only the explanation, no preamble."""
    
    return instruction, input_text, prompt


def generate_generation_task(snippet: CodeSnippet, all_snippets: List[CodeSnippet]) -> Tuple[str, str, str]:
    """Generate code generation task based on pattern."""
    # Find similar snippets for pattern reference
    similar = [s for s in all_snippets if s.language == snippet.language and s.code_hash != snippet.code_hash][:2]
    
    pattern_example = similar[0].content if similar else snippet.content
    
    instruction = f"Write a {snippet.language} function that follows a similar pattern"
    input_text = f"Based on this pattern:\n\n```{snippet.language}\n{pattern_example}\n```\n\nWrite a similar function with a different purpose."
    
    prompt = f"""Based on this code pattern, generate a new function in {snippet.language} that follows similar structure and style but serves a different purpose.

Pattern example:
```{snippet.language}
{pattern_example}
```

Generate only the code, no explanation."""
    
    return instruction, input_text, prompt


def generate_refactoring_task(snippet: CodeSnippet) -> Tuple[str, str, str]:
    """Generate code refactoring task."""
    instruction = "Suggest improvements for this code"
    input_text = f"File: {snippet.path}\nLines: {snippet.start_line}-{snippet.end_line}\n\n```{snippet.language}\n{snippet.content}\n```"
    
    prompt = f"""Analyze this code and suggest specific improvements. Consider:
- Code quality and readability
- Error handling
- Performance optimizations
- Best practices
- Documentation

Code:
```{snippet.language}
{snippet.content}
```

Provide specific, actionable suggestions."""
    
    return instruction, input_text, prompt


def generate_alpaca_examples(
    snippets: List[CodeSnippet],
    task_types: Set[str],
    api_base: str,
    api_key: str,
    model: str,
    api_path: str,
    batch_size: int = 5,
) -> List[Dict]:
    """Generate Alpaca-format examples using LLM."""
    alpaca_examples = []
    total = len(snippets) * len(task_types)
    processed = 0
    failed = 0
    
    print(f"Generating {total} examples...", file=sys.stderr)
    print(f"Processing {len(snippets)} code snippets with {len(task_types)} task types each", file=sys.stderr)
    print("-" * 80, file=sys.stderr)
    
    for snippet_idx, snippet in enumerate(snippets, 1):
        for task_type in task_types:
            processed += 1
            current_num = processed
            
            # Show current progress
            func_name = snippet.function_name or snippet.class_name or "unknown"
            print(f"\n[{current_num}/{total}] Processing: {snippet.path}:{snippet.start_line} ({func_name}) - {task_type}", file=sys.stderr)
            
            try:
                if task_type == "explanation":
                    instruction, input_text, prompt = generate_explanation_task(snippet)
                elif task_type == "generation":
                    instruction, input_text, prompt = generate_generation_task(snippet, snippets)
                elif task_type == "refactoring":
                    instruction, input_text, prompt = generate_refactoring_task(snippet)
                else:
                    continue
                
                print(f"  → Calling API...", file=sys.stderr, end="", flush=True)
                system_prompt = "You are a code analysis assistant. Generate high-quality responses for code-related tasks."
                output = call_doubao(api_base, api_key, model, api_path, system_prompt, prompt)
                
                if output and len(output.strip()) > 10:  # Basic quality check
                    example = {
                        "instruction": instruction,
                        "input": input_text,
                        "output": output,
                    }
                    alpaca_examples.append(example)
                    
                    # Show preview of generated data
                    output_preview = output[:150].replace("\n", " ") + ("..." if len(output) > 150 else "")
                    print(f" ✓ Success ({len(output)} chars)", file=sys.stderr)
                    print(f"  Preview: {output_preview}", file=sys.stderr)
                else:
                    failed += 1
                    print(f" ✗ Failed: Empty or too short response", file=sys.stderr)
                    
            except Exception as e:
                failed += 1
                print(f" ✗ Error: {e}", file=sys.stderr)
            
            # Show summary every 10 examples
            if current_num % 10 == 0:
                success_rate = ((current_num - failed) / current_num * 100) if current_num > 0 else 0
                print(f"\n--- Progress: {current_num}/{total} ({current_num/total*100:.1f}%) | "
                      f"Success: {current_num - failed} | Failed: {failed} | Success rate: {success_rate:.1f}% ---", 
                      file=sys.stderr)
            
            # Small delay to avoid rate limiting
            import time
            time.sleep(0.5)
    
    print("\n" + "=" * 80, file=sys.stderr)
    print(f"Generation complete: {len(alpaca_examples)} successful, {failed} failed out of {total} total", file=sys.stderr)
    
    return alpaca_examples


def deduplicate_examples(examples: List[Dict]) -> List[Dict]:
    """Remove duplicate examples based on content hash."""
    seen = set()
    unique = []
    
    for example in examples:
        # Create hash from instruction + input
        content = f"{example['instruction']}\n{example['input']}"
        content_hash = hashlib.md5(content.encode()).hexdigest()
        
        if content_hash not in seen:
            seen.add(content_hash)
            unique.append(example)
    
    return unique


def validate_examples(examples: List[Dict], min_length: int = 20, max_length: int = 5000) -> List[Dict]:
    """Validate and filter examples."""
    valid = []
    
    for example in examples:
        instruction = example.get("instruction", "").strip()
        input_text = example.get("input", "").strip()
        output = example.get("output", "").strip()
        
        # Check all fields exist and are non-empty
        if not instruction or not input_text or not output:
            continue
        
        # Check length constraints
        if len(output) < min_length or len(output) > max_length:
            continue
        
        # Check for meaningful content (not just whitespace/special chars)
        if len(output.split()) < 5:
            continue
        
        valid.append(example)
    
    return valid


def write_alpaca_dataset(examples: List[Dict], output_path: str) -> None:
    """Write examples to JSONL file in Alpaca format."""
    with open(output_path, "w", encoding="utf-8") as f:
        for example in examples:
            f.write(json.dumps(example, ensure_ascii=False) + "\n")


def generate_summary_report(examples: List[Dict], snippets: List[CodeSnippet]) -> Dict:
    """Generate summary statistics."""
    task_types = defaultdict(int)
    languages = defaultdict(int)
    
    for example in examples:
        instruction = example.get("instruction", "").lower()
        if "explain" in instruction:
            task_types["explanation"] += 1
        elif "write" in instruction or "generate" in instruction:
            task_types["generation"] += 1
        elif "improve" in instruction or "refactor" in instruction:
            task_types["refactoring"] += 1
    
    for snippet in snippets:
        languages[snippet.language] += 1
    
    return {
        "total_examples": len(examples),
        "task_types": dict(task_types),
        "languages": dict(languages),
        "avg_output_length": sum(len(e.get("output", "")) for e in examples) / len(examples) if examples else 0,
    }


def require_env(name: str) -> str:
    """Require environment variable or exit."""
    value = os.getenv(name)
    if not value:
        print(f"Missing required env var: {name}", file=sys.stderr)
        sys.exit(2)
    return value


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Generate Alpaca-format fine-tuning dataset from code directory."
    )
    parser.add_argument(
        "--path",
        default=".",
        help="Root directory to analyze (default: current directory)",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output JSONL file path",
    )
    parser.add_argument(
        "--max-examples",
        type=int,
        default=100,
        help="Maximum examples to generate (default: 100)",
    )
    parser.add_argument(
        "--task-types",
        default="explanation,generation,refactoring",
        help="Comma-separated task types: explanation,generation,refactoring (default: all)",
    )
    parser.add_argument(
        "--ext",
        action="append",
        help="File extension to include (repeatable, default: all common extensions)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=5,
        help="Batch size for API calls (default: 5)",
    )
    parser.add_argument(
        "--min-complexity",
        type=int,
        default=0,
        help="Minimum code complexity to include (default: 0)",
    )
    parser.add_argument(
        "--api-path",
        default=os.getenv("DOUBAO_API_PATH", "/chat/completions"),
        help="API endpoint path",
    )
    return parser.parse_args()


def main() -> int:
    """Main entry point."""
    args = parse_args()
    
    # Get API credentials
    api_base = require_env("DOUBAO_API_BASE")
    api_key = require_env("DOUBAO_API_KEY")
    model = require_env("DOUBAO_MODEL")
    
    # Parse task types
    task_types = set(t.strip() for t in args.task_types.split(",") if t.strip())
    valid_task_types = {"explanation", "generation", "refactoring"}
    task_types = task_types & valid_task_types
    if not task_types:
        print("Error: No valid task types specified", file=sys.stderr)
        return 1
    
    # Determine file extensions
    exts = set(args.ext) if args.ext else DEFAULT_EXTS
    
    # Analyze code directory
    root = os.path.abspath(args.path)
    snippets = analyze_code_directory(root, exts, args.min_complexity)
    
    if not snippets:
        print("Error: No code snippets found", file=sys.stderr)
        return 1
    
    # Limit snippets if needed
    if len(snippets) * len(task_types) > args.max_examples:
        # Reduce snippets to fit max_examples
        snippets = snippets[:args.max_examples // len(task_types) + 1]
    
    # Generate Alpaca examples
    examples = generate_alpaca_examples(
        snippets,
        task_types,
        api_base,
        api_key,
        model,
        args.api_path,
        args.batch_size,
    )
    
    # Apply quality controls
    print("Applying quality controls...", file=sys.stderr)
    examples = deduplicate_examples(examples)
    examples = validate_examples(examples)
    
    # Limit to max_examples
    if len(examples) > args.max_examples:
        examples = examples[:args.max_examples]
    
    # Write output
    print(f"Writing {len(examples)} examples to {args.output}...", file=sys.stderr)
    write_alpaca_dataset(examples, args.output)
    
    # Generate and print summary
    summary = generate_summary_report(examples, snippets)
    print("\n=== Summary ===", file=sys.stderr)
    print(f"Total examples: {summary['total_examples']}", file=sys.stderr)
    print(f"Task types: {summary['task_types']}", file=sys.stderr)
    print(f"Languages: {summary['languages']}", file=sys.stderr)
    print(f"Average output length: {summary['avg_output_length']:.0f} chars", file=sys.stderr)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
