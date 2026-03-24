# fixitnow

[![Built with Claude Code](https://img.shields.io/badge/Built%20with-Claude%20Code-blue?logo=anthropic&logoColor=white)](https://claude.ai/code)


Paste your error log. Get an automatic fix PR on your repo.

```bash
pip install -r requirements.txt
python app.py
# Open http://localhost:5000
```

## Why fixitnow?

You have an error in production. You know the stack trace. You know the repo. Instead of context-switching to your editor, let AI read the code, understand the bug, and create a PR for you in 30 seconds. You review and merge.

## Features

- **4 Language Support** - Python traceback, Node.js stack, Go panic, Rust panic
- **Smart Context** - Fetches only the relevant files from your repo based on the stack trace
- **Guardrails** - Max 5 files, max 100 LOC per file, no secret files, no dangerous patterns
- **Real PRs** - Creates a branch, commits the fix, opens a PR with full explanation
- **Confidence Score** - AI rates how confident it is in the fix
- **Test Suggestions** - Each PR includes suggested tests to prevent regression

## Quickstart

```bash
# Clone and install
git clone https://github.com/you/fixitnow && cd fixitnow
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env with your OPENAI_API_KEY and GITHUB_TOKEN

# Run
python app.py
```

Open http://localhost:5000, paste your error log, enter your repo URL, and click "Fix It Now".

## How It Works

```
Error Log (paste)
      |
  [Error Parser] -- extract type, message, file, line, stack trace
      |
  [Repo Analyzer] -- fetch relevant source files from GitHub
      |
  [Fix Generator] -- LLM generates explanation + unified diff
      |
  [Guardrails] -- safety checks (max files, max LOC, no secrets)
      |
  [PR Creator] -- create branch, commit fix, open PR
      |
  Pull Request URL
```

## Safety Guardrails

fixitnow enforces strict limits on automated PRs:

- Maximum 5 files changed per PR
- Maximum 100 lines changed per file
- Maximum 300 total diff lines
- Never modifies `.env`, credentials, or secret files
- Warns on dangerous patterns (`eval`, `exec`, `rm -rf`, `DROP TABLE`)
- Confidence score visible on every PR

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `OPENAI_API_KEY` | Yes | OpenAI API key |
| `GITHUB_TOKEN` | Yes | GitHub personal access token (needs `repo` scope) |
| `SECRET_KEY` | No | Flask secret key |
| `PORT` | No | Server port (default: 5000) |

## Supported Error Formats

**Python:**
```
Traceback (most recent call last):
  File "app.py", line 42, in handler
    result = process(data)
TypeError: process() missing 1 required argument
```

**Node.js:**
```
TypeError: Cannot read properties of undefined (reading 'map')
    at processData (/app/src/handlers.js:15:23)
    at Router.handle (/app/node_modules/express/lib/router/index.js:174:3)
```

**Go:**
```
panic: runtime error: index out of range [5] with length 3

goroutine 1 [running]:
main.process(...)
        /app/main.go:42 +0x1a8
```

**Rust:**
```
thread 'main' panicked at 'index out of bounds: the len is 3 but the index is 5', src/main.rs:42:10
```

## License

MIT
