"""Generate fix suggestions using LLM (OpenAI API)."""

import json
from typing import Any

from openai import OpenAI


class FixGenerator:
    """Send error context to LLM and generate a fix."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini"):
        self.client = OpenAI(api_key=api_key)
        self.model = model

    def generate(self, parsed_error: dict, repo_context: dict) -> dict[str, Any]:
        """Generate a fix based on the error and repo context.

        Returns:
            {
                "explanation": str,     # Why the bug occurred
                "fix_description": str, # What the fix does
                "changes": [            # List of file changes
                    {
                        "file": str,
                        "original": str,
                        "fixed": str,
                        "diff": str,
                    }
                ],
                "test_suggestions": [str],  # Suggested tests
                "confidence": float,        # 0-1 confidence score
            }
        """
        prompt = self._build_prompt(parsed_error, repo_context)

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
            temperature=0.2,
            max_tokens=4096,
            response_format={"type": "json_object"},
        )

        raw = response.choices[0].message.content
        try:
            result = json.loads(raw)
        except json.JSONDecodeError:
            result = {
                "explanation": raw,
                "fix_description": "Could not parse structured response",
                "changes": [],
                "test_suggestions": [],
                "confidence": 0.3,
            }

        # Normalize the result
        return {
            "explanation": result.get("explanation", ""),
            "fix_description": result.get("fix_description", ""),
            "changes": result.get("changes", []),
            "test_suggestions": result.get("test_suggestions", []),
            "confidence": min(1.0, max(0.0, float(result.get("confidence", 0.5)))),
            "model": self.model,
        }

    def _build_prompt(self, parsed_error: dict, repo_context: dict) -> str:
        """Build the prompt for the LLM."""
        parts = []

        parts.append("## Error Information")
        parts.append(f"Language: {parsed_error.get('language', 'unknown')}")
        parts.append(f"Error Type: {parsed_error.get('error_type', 'unknown')}")
        parts.append(f"Error Message: {parsed_error.get('error_message', '')}")

        if parsed_error.get("file"):
            parts.append(f"File: {parsed_error['file']}")
        if parsed_error.get("line"):
            parts.append(f"Line: {parsed_error['line']}")

        if parsed_error.get("stack_trace"):
            parts.append("\n## Stack Trace")
            for frame in parsed_error["stack_trace"][:10]:
                line = f"  {frame.get('file', '?')}:{frame.get('line', '?')}"
                if frame.get("function"):
                    line += f" in {frame['function']}"
                parts.append(line)

        parts.append(f"\n## Repository: {repo_context.get('owner')}/{repo_context.get('repo_name')}")
        parts.append(f"Primary Language: {repo_context.get('language', 'unknown')}")

        if repo_context.get("tree_structure"):
            parts.append("\n## Project Structure")
            for item in repo_context["tree_structure"][:20]:
                parts.append(f"  {item}")

        if repo_context.get("files"):
            parts.append("\n## Relevant Source Files")
            for filepath, content in repo_context["files"].items():
                # Truncate large files
                if len(content) > 10000:
                    content = content[:10000] + "\n... (truncated)"
                parts.append(f"\n### {filepath}")
                parts.append(f"```\n{content}\n```")

        parts.append(f"\n## Raw Error Log\n```\n{parsed_error.get('raw', '')[:3000]}\n```")

        return "\n".join(parts)


SYSTEM_PROMPT = """You are an expert software debugger. Given an error log and relevant source code from a GitHub repository, you must:

1. Analyze the root cause of the error
2. Generate a precise fix

Respond with a JSON object containing:
{
    "explanation": "Clear explanation of WHY the bug occurred",
    "fix_description": "What your fix does and why it works",
    "changes": [
        {
            "file": "path/to/file.ext",
            "original": "the exact original lines that need to change",
            "fixed": "the corrected replacement lines",
            "diff": "unified diff format showing the change"
        }
    ],
    "test_suggestions": [
        "Suggestion for a test to prevent regression"
    ],
    "confidence": 0.85
}

Rules:
- Make MINIMAL changes. Fix only the bug, don't refactor.
- The "original" field must match the source code exactly.
- The "diff" must be a valid unified diff.
- Include line numbers in context.
- confidence: 0.0-1.0 based on how certain you are.
- If you're unsure, set confidence below 0.5.
- Maximum 5 files changed, 100 lines per file."""
