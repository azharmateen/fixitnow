"""Parse error logs from multiple languages and extract structured information."""

import re
from typing import Any


class ErrorParser:
    """Parse error logs from Python, Node.js, Go, and Rust."""

    def parse(self, log: str) -> dict[str, Any]:
        """Parse an error log and return structured error info."""
        log = log.strip()

        # Try each parser in order
        for parser_fn in [
            self._parse_python,
            self._parse_nodejs,
            self._parse_go_panic,
            self._parse_rust_panic,
            self._parse_generic,
        ]:
            result = parser_fn(log)
            if result and result.get("error_type"):
                return result

        return {
            "language": "unknown",
            "error_type": None,
            "error_message": log[:500],
            "file": None,
            "line": None,
            "column": None,
            "stack_trace": [],
            "raw": log,
        }

    def _parse_python(self, log: str) -> dict | None:
        """Parse Python traceback."""
        # Match: Traceback (most recent call last):
        if "Traceback (most recent call last)" not in log:
            return None

        stack_trace = []
        error_type = None
        error_message = ""
        main_file = None
        main_line = None

        # Extract stack frames
        frame_pattern = re.compile(
            r'File "([^"]+)", line (\d+)(?:, in (.+))?'
        )
        for match in frame_pattern.finditer(log):
            frame = {
                "file": match.group(1),
                "line": int(match.group(2)),
                "function": match.group(3) or "<module>",
            }
            stack_trace.append(frame)
            # The last frame is typically the most relevant
            main_file = frame["file"]
            main_line = frame["line"]

        # Extract error type and message (last line after traceback)
        lines = log.split("\n")
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            # Match: ErrorType: message
            err_match = re.match(r"^(\w+(?:Error|Exception|Warning))\s*:\s*(.+)$", line)
            if err_match:
                error_type = err_match.group(1)
                error_message = err_match.group(2)
                break
            # Match bare error type
            err_match2 = re.match(r"^(\w+(?:Error|Exception|Warning))$", line)
            if err_match2:
                error_type = err_match2.group(1)
                break

        if not error_type:
            return None

        return {
            "language": "python",
            "error_type": error_type,
            "error_message": error_message,
            "file": main_file,
            "line": main_line,
            "column": None,
            "stack_trace": stack_trace,
            "raw": log,
        }

    def _parse_nodejs(self, log: str) -> dict | None:
        """Parse Node.js error stack trace."""
        # Match patterns like:
        # TypeError: Cannot read properties of undefined
        #     at Object.<anonymous> (/path/to/file.js:10:5)
        #     at Module._compile (node:internal/modules/cjs/loader:1376:14)

        err_match = re.search(
            r"^(\w+(?:Error|Exception|TypeError|RangeError|ReferenceError|SyntaxError))\s*:\s*(.+)$",
            log,
            re.MULTILINE,
        )
        if not err_match:
            return None

        error_type = err_match.group(1)
        error_message = err_match.group(2).strip()

        # Extract stack frames
        stack_trace = []
        frame_pattern = re.compile(r"at\s+(.+?)\s+\(([^:]+):(\d+):(\d+)\)")
        for match in frame_pattern.finditer(log):
            frame = {
                "file": match.group(2),
                "line": int(match.group(3)),
                "column": int(match.group(4)),
                "function": match.group(1),
            }
            stack_trace.append(frame)

        # Also try: at /path/to/file.js:10:5 (no function name)
        bare_frame = re.compile(r"at\s+([^(:]+):(\d+):(\d+)")
        for match in bare_frame.finditer(log):
            frame = {
                "file": match.group(1).strip(),
                "line": int(match.group(2)),
                "column": int(match.group(3)),
                "function": "<anonymous>",
            }
            if not any(f["file"] == frame["file"] and f["line"] == frame["line"] for f in stack_trace):
                stack_trace.append(frame)

        # First non-internal frame is the relevant one
        main_file = None
        main_line = None
        for frame in stack_trace:
            if "node:" not in frame["file"] and "node_modules" not in frame["file"]:
                main_file = frame["file"]
                main_line = frame["line"]
                break

        if not main_file and stack_trace:
            main_file = stack_trace[0]["file"]
            main_line = stack_trace[0]["line"]

        return {
            "language": "javascript",
            "error_type": error_type,
            "error_message": error_message,
            "file": main_file,
            "line": main_line,
            "column": stack_trace[0]["column"] if stack_trace else None,
            "stack_trace": stack_trace,
            "raw": log,
        }

    def _parse_go_panic(self, log: str) -> dict | None:
        """Parse Go panic stack trace."""
        # Match: panic: runtime error: ...
        # or: goroutine 1 [running]:
        panic_match = re.search(r"^panic:\s*(.+)$", log, re.MULTILINE)
        if not panic_match and "goroutine" not in log:
            return None

        error_message = panic_match.group(1) if panic_match else "goroutine panic"
        error_type = "panic"

        # Check for runtime error type
        runtime_match = re.search(r"runtime error:\s*(.+)", error_message)
        if runtime_match:
            error_type = "runtime error"
            error_message = runtime_match.group(1)

        # Extract stack frames: /path/to/file.go:42 +0x1a8
        stack_trace = []
        frame_pattern = re.compile(r"^\s*([^\s]+\.go):(\d+)", re.MULTILINE)
        for match in frame_pattern.finditer(log):
            frame = {
                "file": match.group(1),
                "line": int(match.group(2)),
                "function": "",
            }
            stack_trace.append(frame)

        # Also extract function names
        func_pattern = re.compile(r"^([a-zA-Z0-9_./]+)\(.*?\)$", re.MULTILINE)
        func_matches = list(func_pattern.finditer(log))
        for i, frame in enumerate(stack_trace):
            if i < len(func_matches):
                frame["function"] = func_matches[i].group(1)

        main_file = None
        main_line = None
        for frame in stack_trace:
            if "runtime/" not in frame["file"] and "testing/" not in frame["file"]:
                main_file = frame["file"]
                main_line = frame["line"]
                break

        return {
            "language": "go",
            "error_type": error_type,
            "error_message": error_message,
            "file": main_file,
            "line": main_line,
            "column": None,
            "stack_trace": stack_trace,
            "raw": log,
        }

    def _parse_rust_panic(self, log: str) -> dict | None:
        """Parse Rust panic output."""
        # Match: thread 'main' panicked at 'message', src/main.rs:10:5
        panic_match = re.search(
            r"thread '([^']+)' panicked at ['\"](.+?)['\"],?\s*([^:]+):(\d+):(\d+)",
            log,
        )
        if not panic_match:
            # Also try: thread 'main' panicked at src/main.rs:10:5:
            panic_match2 = re.search(
                r"thread '([^']+)' panicked at ([^:]+):(\d+):(\d+):\s*\n\s*(.+)",
                log,
            )
            if panic_match2:
                return {
                    "language": "rust",
                    "error_type": "panic",
                    "error_message": panic_match2.group(5).strip(),
                    "file": panic_match2.group(2).strip(),
                    "line": int(panic_match2.group(3)),
                    "column": int(panic_match2.group(4)),
                    "stack_trace": self._extract_rust_backtrace(log),
                    "raw": log,
                }
            return None

        return {
            "language": "rust",
            "error_type": "panic",
            "error_message": panic_match.group(2),
            "file": panic_match.group(3).strip(),
            "line": int(panic_match.group(4)),
            "column": int(panic_match.group(5)),
            "stack_trace": self._extract_rust_backtrace(log),
            "raw": log,
        }

    def _extract_rust_backtrace(self, log: str) -> list[dict]:
        """Extract Rust backtrace frames."""
        stack = []
        frame_pattern = re.compile(r"(\d+):\s+\w+ - (.+?)(?:\s+at\s+(.+?):(\d+))?$", re.MULTILINE)
        for match in frame_pattern.finditer(log):
            frame = {
                "function": match.group(2),
                "file": match.group(3) or "",
                "line": int(match.group(4)) if match.group(4) else 0,
            }
            stack.append(frame)
        return stack

    def _parse_generic(self, log: str) -> dict | None:
        """Try to extract error info from any format."""
        # Look for common error patterns
        patterns = [
            # Error: message at file:line
            re.compile(r"(?:Error|ERROR|error):\s*(.+?)\s+(?:at|in)\s+([^\s:]+):(\d+)"),
            # file:line: error: message
            re.compile(r"([^\s:]+):(\d+):\s*(?:error|Error):\s*(.+)"),
            # [ERROR] message
            re.compile(r"\[ERROR\]\s*(.+)"),
        ]

        for pattern in patterns:
            match = pattern.search(log)
            if match:
                groups = match.groups()
                if len(groups) == 3:
                    if groups[0] and not groups[0][0].isdigit():
                        return {
                            "language": "unknown",
                            "error_type": "Error",
                            "error_message": groups[0],
                            "file": groups[1],
                            "line": int(groups[2]) if groups[2].isdigit() else None,
                            "column": None,
                            "stack_trace": [],
                            "raw": log,
                        }
                    else:
                        return {
                            "language": "unknown",
                            "error_type": "Error",
                            "error_message": groups[2],
                            "file": groups[0],
                            "line": int(groups[1]) if groups[1].isdigit() else None,
                            "column": None,
                            "stack_trace": [],
                            "raw": log,
                        }

        return None
