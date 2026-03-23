"""Safety checks before creating a PR."""

from typing import Any


class GuardrailChecker:
    """Validate that a proposed fix meets safety criteria."""

    MAX_FILES_CHANGED = 5
    MAX_LINES_PER_FILE = 100
    MAX_TOTAL_DIFF_LINES = 300

    # Files that should never be modified by automated fixes
    PROTECTED_FILES = {
        ".env",
        ".env.local",
        ".env.production",
        "credentials.json",
        "secrets.yaml",
        "secrets.yml",
        ".npmrc",
        ".pypirc",
        "id_rsa",
        "id_ed25519",
        "authorized_keys",
        "docker-compose.prod.yml",
    }

    # File patterns that need extra scrutiny
    SENSITIVE_PATTERNS = [
        "password",
        "secret",
        "token",
        "credential",
        "api_key",
        "apikey",
        "private_key",
    ]

    def check(self, fix_result: dict[str, Any]) -> dict[str, Any]:
        """Run all safety checks on a proposed fix.

        Returns:
            {
                "passed": bool,
                "violations": [str],
                "warnings": [str],
            }
        """
        violations = []
        warnings = []
        changes = fix_result.get("changes", [])

        # Check number of files
        if len(changes) > self.MAX_FILES_CHANGED:
            violations.append(
                f"Too many files changed: {len(changes)} (max {self.MAX_FILES_CHANGED})"
            )

        # Check each changed file
        for change in changes:
            filepath = change.get("file", "")
            fixed = change.get("fixed", "")
            original = change.get("original", "")
            diff = change.get("diff", "")

            # Check protected files
            filename = filepath.split("/")[-1] if filepath else ""
            if filename in self.PROTECTED_FILES:
                violations.append(f"Cannot modify protected file: {filepath}")

            if any(pat in filepath.lower() for pat in ["secret", "credential", "key", ".env"]):
                violations.append(f"Cannot modify sensitive file: {filepath}")

            # Check diff size
            diff_lines = len(diff.split("\n")) if diff else 0
            fixed_lines = len(fixed.split("\n")) if fixed else 0
            change_size = max(diff_lines, fixed_lines)

            if change_size > self.MAX_LINES_PER_FILE:
                violations.append(
                    f"Change too large in {filepath}: {change_size} lines (max {self.MAX_LINES_PER_FILE})"
                )

            # Check for sensitive content in changes
            for pattern in self.SENSITIVE_PATTERNS:
                if pattern in fixed.lower() and pattern not in original.lower():
                    warnings.append(
                        f"New sensitive content detected in {filepath}: '{pattern}'"
                    )

            # Check for obviously dangerous patterns
            dangerous_patterns = [
                ("rm -rf /", "Destructive file deletion"),
                ("DROP TABLE", "Database table deletion"),
                ("DROP DATABASE", "Database deletion"),
                ("eval(", "Dynamic code evaluation"),
                ("exec(", "Dynamic code execution"),
                ("os.system(", "System command execution"),
                ("subprocess.call(", "Subprocess call"),
                ("child_process", "Child process execution"),
            ]

            for pattern, description in dangerous_patterns:
                if pattern in fixed and pattern not in original:
                    warnings.append(
                        f"Potentially dangerous pattern in {filepath}: {description}"
                    )

        # Check total diff size
        total_lines = sum(
            len(c.get("diff", "").split("\n"))
            for c in changes
        )
        if total_lines > self.MAX_TOTAL_DIFF_LINES:
            violations.append(
                f"Total diff too large: {total_lines} lines (max {self.MAX_TOTAL_DIFF_LINES})"
            )

        # Check confidence
        confidence = fix_result.get("confidence", 0)
        if confidence < 0.3:
            warnings.append(f"Very low confidence: {confidence:.0%}")

        return {
            "passed": len(violations) == 0,
            "violations": violations,
            "warnings": warnings,
        }
