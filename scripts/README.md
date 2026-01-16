# Code Analysis Tools

This directory contains Python CLI tools for analyzing and working with local code directories.

## Tools

- **chatcode.py**: Chat with your local code directory using the Doubao API
- **generate_alpaca_dataset.py**: Generate Alpaca-format fine-tuning datasets from code directories

---

# chatcode - Chat with Your Local Code Directory

A simple Python CLI tool that lets you ask questions about your local codebase using the Doubao API. It searches your code using keyword matching, extracts relevant snippets, and sends them to an LLM for intelligent answers with real-time streaming output.

## Features

- **Simple keyword-based search**: Finds relevant code snippets by matching keywords from your question
- **Context-aware**: Includes surrounding lines around matches for better understanding
- **Streaming output**: Real-time display of AI responses as they are generated
- **Interactive mode**: Chat continuously with your codebase
- **One-shot mode**: Ask a single question and get an answer
- **Interrupt support**: Press ESC or Ctrl-C to interrupt streaming responses
- **Configurable**: Customize file types, search scope, and context size
- **Smart filtering**: Automatically ignores common build/vendor directories
- **Environment file support**: Loads configuration from `.env` file in the scripts directory

## Requirements

- Python 3.7+
- Doubao API access (API key and base URL), use your own API access, or ask the maintainer
- `requests` library (install via `pip install requests`)
- `python-dotenv` library (install via `pip install python-dotenv`)

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configuration

The tool supports configuration via environment variables or a `.env` file. The `.env` file takes precedence if it exists in the `scripts/` directory.

**Option A: Using `.env` file (Recommended)**

Create a `.env` file in the `scripts/` directory:

```bash
# scripts/.env
DOUBAO_API_BASE=https://your-doubao-api-endpoint.com
DOUBAO_API_KEY=your-api-key-here
DOUBAO_MODEL=your-model-name
DOUBAO_API_PATH=/chat/completions  # Optional, default if not set
```

**Option B: Using Environment Variables**

Set the following environment variables:

```bash
export DOUBAO_API_BASE="https://your-doubao-api-endpoint.com"
export DOUBAO_API_KEY="your-api-key-here"
export DOUBAO_MODEL="your-model-name"
```

Optional:
```bash
export DOUBAO_API_PATH="/chat/completions"  # Default if not set
```

### 3. Make Script Executable (Optional)

```bash
chmod +x scripts/chatcode.py
```

## Usage

### Interactive Mode

Start an interactive chat session:

```bash
python scripts/chatcode.py
```

Then ask questions. Responses will stream in real-time:
```
> How does authentication work?
[Response streams in real-time as it's generated...]
> Where is the database connection configured?
[Response streams in real-time...]
> exit
```

**Interrupting Responses**: While a response is streaming, you can:
- Press **ESC** to interrupt the current response
- Press **Ctrl-C** to interrupt and return to the prompt (in interactive mode) or exit (in one-shot mode)

### One-Shot Mode

Ask a single question:

```bash
python scripts/chatcode.py "How does authentication work?" --path /path/to/code
```

The response will stream in real-time. Press Ctrl-C to interrupt if needed.

### Command-Line Options

```
positional arguments:
  question              Question to ask. If omitted, starts interactive mode.

optional arguments:
  --path PATH           Root directory to search (default: current directory)
  --ext EXT             File extension to include (repeatable, e.g., --ext .py --ext .js)
  --max-files N         Maximum files to scan (default: 2000)
  --max-snippets N      Maximum snippets to include in context (default: 12)
  --context-lines N     Lines of context around each match (default: 4)
  --max-context-chars N Maximum characters of snippets to send (default: 12000)
  --case-sensitive      Use case-sensitive keyword matching
  --api-path PATH       API endpoint path (default: /chat/completions)
```

## Examples

### Search Python files only

```bash
python scripts/chatcode.py "How are errors handled?" --ext .py
```

### Search specific directory

```bash
python scripts/chatcode.py "What API endpoints exist?" --path ./src/api
```

### Increase context for complex questions

```bash
python scripts/chatcode.py "Explain the authentication flow" \
  --max-snippets 20 \
  --context-lines 8 \
  --max-context-chars 20000
```

### Case-sensitive search

```bash
python scripts/chatcode.py "find UserService" --case-sensitive
```

## How It Works

1. **Keyword Extraction**: Extracts keywords from your question
2. **File Scanning**: Walks through your codebase (respecting `.gitignore` patterns)
3. **Snippet Extraction**: Finds lines matching keywords and includes surrounding context
4. **Scoring & Ranking**: Ranks snippets by relevance (number of keyword matches)
5. **Context Building**: Assembles top snippets with file paths and line numbers
6. **LLM Query**: Sends question + code context to Doubao API with streaming enabled
7. **Streaming Response**: Displays AI-generated answer in real-time as it's generated
8. **Interrupt Handling**: Supports ESC key and Ctrl-C to interrupt streaming responses

## Ignored Directories

The tool automatically ignores common build/vendor directories:
- `.git`, `.hg`, `.svn`
- `node_modules`, `__pycache__`
- `dist`, `build`, `venv`, `.venv`
- `.mypy_cache`, `.pytest_cache`
- `.idea`, `.vscode`
- Any directory starting with `.`

## Default File Types

By default, the tool searches these file extensions:
- Code: `.py`, `.js`, `.jsx`, `.ts`, `.tsx`, `.java`, `.go`, `.rs`, `.cpp`, `.c`, `.h`, `.hpp`, `.cs`, `.rb`, `.php`, `.kt`, `.swift`, `.scala`
- Config: `.yaml`, `.yml`, `.toml`, `.json`
- Scripts: `.sh`, `.sql`
- Docs: `.md`

Use `--ext` to override and search only specific file types.

## Interrupting Responses

The tool supports interrupting streaming responses in two ways:

### ESC Key
- Press **ESC** during streaming to immediately stop the current response
- The tool will display `[Interrupted by ESC key]` and return to the prompt
- Works in both interactive and one-shot modes

### Ctrl-C
- Press **Ctrl-C** during streaming to interrupt the response
- In **interactive mode**: Returns to the prompt, allowing you to ask another question
- In **one-shot mode**: Exits the program with exit code 130
- The tool will display `[Interrupted by Ctrl-C]` or `[Interrupted]`

**Note**: Interrupting a response will stop the streaming immediately, but the partial response that was already displayed will remain visible.

## Troubleshooting

### "Missing required env var" error

Make sure all required environment variables are set either in:
- A `.env` file in the `scripts/` directory, OR
- Environment variables:
  - `DOUBAO_API_BASE`
  - `DOUBAO_API_KEY`
  - `DOUBAO_MODEL`

### No snippets found

- Try using more specific keywords
- Check that your `--path` points to the correct directory
- Verify file extensions match your codebase (use `--ext` if needed)
- Increase `--max-files` if your codebase is large

### API errors

- Verify your API endpoint URL is correct
- Check that your API key is valid
- Ensure the model name matches what your API supports
- Check network connectivity
- Ensure the API supports streaming (streaming is enabled by default)

### Streaming or interrupt issues

- **Streaming not working**: Ensure your API endpoint supports streaming responses
- **ESC key not working**: Make sure you're running in an interactive terminal (not piped input)
- **Program appears stuck after response**: This should be fixed, but if it happens, try pressing Enter or Ctrl-C
- **Formatting issues**: If output formatting looks wrong, ensure your terminal supports the output encoding

## Limitations

- Uses simple keyword matching (not semantic search)
- May miss relevant code if keywords don't match exactly
- Large codebases may take time to scan
- Context is limited by `--max-context-chars` to fit API limits
- Streaming requires API support for Server-Sent Events (SSE) format
- Interrupt functionality (ESC/Ctrl-C) works best in interactive terminals

## License

This tool is provided as-is for local development use.

---

# generate_alpaca_dataset - Generate Fine-Tuning Datasets from Code

A Python CLI tool that analyzes a local code directory and generates Alpaca-format fine-tuning datasets. It uses hybrid analysis (static code parsing + LLM enhancement) to create diverse training examples covering code explanation, code generation, and refactoring tasks.

## Features

- **Static Code Analysis**: Extracts functions, classes, and code snippets using AST parsing (Python) and pattern matching (other languages)
- **LLM-Enhanced Generation**: Uses Doubao API to generate high-quality Q&A pairs from code snippets
- **Multiple Task Types**: Generates explanation, code generation, and refactoring tasks
- **Quality Controls**: Automatic deduplication, validation, and filtering
- **Alpaca Format**: Outputs standard Alpaca JSONL format for fine-tuning

## Requirements

- Python 3.7+
- Doubao API access (same environment variables as chatcode)

## Setup

### Environment Variables

Same as chatcode - set these environment variables:

```bash
export DOUBAO_API_BASE="https://your-doubao-api-endpoint.com"
export DOUBAO_API_KEY="your-api-key-here"
export DOUBAO_MODEL="your-model-name"
```

Optional:
```bash
export DOUBAO_API_PATH="/chat/completions"  # Default if not set
```

## Usage

### Basic Usage

Generate a dataset from the current directory:

```bash
python scripts/generate_alpaca_dataset.py --output dataset.jsonl
```

### Generate from Specific Directory

```bash
python scripts/generate_alpaca_dataset.py \
  --path /path/to/code \
  --output dataset.jsonl
```

### Limit Examples and Task Types

```bash
python scripts/generate_alpaca_dataset.py \
  --output dataset.jsonl \
  --max-examples 50 \
  --task-types explanation,refactoring
```

### Filter by File Type

```bash
python scripts/generate_alpaca_dataset.py \
  --output dataset.jsonl \
  --ext .py \
  --ext .js
```

### Command-Line Options

```
required arguments:
  --output PATH          Output JSONL file path

optional arguments:
  --path PATH            Root directory to analyze (default: current directory)
  --max-examples N       Maximum examples to generate (default: 100)
  --task-types TYPES     Comma-separated task types: explanation,generation,refactoring (default: all)
  --ext EXT              File extension to include (repeatable, default: all common extensions)
  --batch-size N         Batch size for API calls (default: 5)
  --min-complexity N     Minimum code complexity to include (default: 0)
  --api-path PATH        API endpoint path (default: /chat/completions)
```

## Examples

### Generate Explanation Tasks Only

```bash
python scripts/generate_alpaca_dataset.py \
  --output explanations.jsonl \
  --task-types explanation \
  --max-examples 200
```

### Generate from Python Code Only

```bash
python scripts/generate_alpaca_dataset.py \
  --output python_dataset.jsonl \
  --ext .py \
  --min-complexity 2
```

### Generate All Task Types

```bash
python scripts/generate_alpaca_dataset.py \
  --output full_dataset.jsonl \
  --task-types explanation,generation,refactoring \
  --max-examples 300
```

## How It Works

1. **Static Analysis**: 
   - Scans code directory for files matching specified extensions
   - Extracts functions and classes using AST parsing (Python) or pattern matching (other languages)
   - Calculates complexity metrics and extracts metadata (docstrings, imports, etc.)

2. **LLM Generation**:
   - For each code snippet and task type, generates a prompt
   - Calls Doubao API to generate instruction/input/output pairs
   - Creates diverse examples covering different aspects of the code

3. **Quality Controls**:
   - Deduplicates examples based on content hash
   - Validates examples (non-empty, meaningful length, etc.)
   - Filters by complexity and other criteria

4. **Output**:
   - Writes Alpaca-format JSONL file
   - Generates summary statistics

## Output Format

The tool generates JSONL files where each line is a JSON object in Alpaca format:

```json
{
  "instruction": "Explain what this code does",
  "input": "File: src/auth.py\nLines: 10-25\n\n```python\ndef authenticate_user(username, password):\n    # ... code ...\n```",
  "output": "This function authenticates a user by checking credentials..."
}
```

## Task Types

### Explanation
- **Instruction**: "Explain what this code does"
- **Input**: Code snippet with file path and line numbers
- **Output**: Detailed explanation of the code's purpose, logic, and behavior

### Generation
- **Instruction**: "Write a [language] function that follows a similar pattern"
- **Input**: Example code pattern
- **Output**: New code following the same pattern but with different purpose

### Refactoring
- **Instruction**: "Suggest improvements for this code"
- **Input**: Code snippet with file path and line numbers
- **Output**: Specific, actionable suggestions for improvement

## Quality Controls

The tool applies several quality controls:

- **Deduplication**: Removes duplicate examples based on instruction+input hash
- **Length Validation**: Filters examples that are too short (< 20 chars) or too long (> 5000 chars)
- **Content Validation**: Ensures all fields (instruction, input, output) are non-empty and meaningful
- **Complexity Filtering**: Can filter by minimum code complexity (using `--min-complexity`)

## Summary Report

After generation, the tool prints a summary including:
- Total examples generated
- Breakdown by task type
- Breakdown by programming language
- Average output length

Example:
```
=== Summary ===
Total examples: 150
Task types: {'explanation': 50, 'generation': 50, 'refactoring': 50}
Languages: {'python': 100, 'javascript': 30, 'typescript': 20}
Average output length: 245 chars
```

## Supported Languages

The tool supports static analysis for:
- **Python**: Full AST parsing with function/class extraction
- **JavaScript/TypeScript**: Pattern-based function extraction
- **Java/C/C++**: Pattern-based function/class extraction
- **Go**: Pattern-based function/type extraction
- **Other languages**: Basic pattern matching

For best results, use Python code or languages with clear function/class definitions.

## Troubleshooting

### "No code snippets found"

- Check that `--path` points to a directory with code files
- Verify file extensions match your codebase (use `--ext` to specify)
- Try lowering `--min-complexity` if set too high

### API errors or rate limiting

- The tool includes a small delay between API calls (0.5s)
- Reduce `--max-examples` or `--batch-size` if hitting rate limits
- Check API credentials and network connectivity

### Low quality examples

- Increase `--min-complexity` to focus on more substantial code
- Filter by specific file types using `--ext`
- The tool automatically filters low-quality examples, but you can review the output

## Limitations

- Static analysis is most accurate for Python (uses AST); other languages use pattern matching
- Large codebases may take significant time to process
- API calls are sequential (with small delays) to avoid rate limiting
- Generated quality depends on the LLM model used

## License

This tool is provided as-is for local development use.
