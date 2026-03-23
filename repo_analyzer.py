"""Analyze a GitHub repository to build context for fix generation."""

import re
from typing import Any

from github import Github, GithubException


class RepoAnalyzer:
    """Fetch relevant files from a GitHub repo based on the error stack trace."""

    MAX_FILE_SIZE = 50_000  # 50KB max per file
    MAX_FILES = 5

    def __init__(self, github_token: str):
        self.gh = Github(github_token)

    def parse_repo_url(self, url: str) -> tuple[str, str]:
        """Extract owner and repo name from a GitHub URL.

        Supports:
          - https://github.com/owner/repo
          - https://github.com/owner/repo.git
          - git@github.com:owner/repo.git
          - owner/repo
        """
        url = url.strip().rstrip("/")

        # git@github.com:owner/repo.git
        ssh_match = re.match(r"git@github\.com:([^/]+)/([^/.]+)(?:\.git)?", url)
        if ssh_match:
            return ssh_match.group(1), ssh_match.group(2)

        # https://github.com/owner/repo
        https_match = re.match(r"https?://github\.com/([^/]+)/([^/.]+)(?:\.git)?", url)
        if https_match:
            return https_match.group(1), https_match.group(2)

        # owner/repo
        if "/" in url and not url.startswith("http"):
            parts = url.split("/")
            if len(parts) == 2:
                return parts[0], parts[1]

        raise ValueError(f"Cannot parse repository URL: {url}")

    def get_context(self, owner: str, repo_name: str, parsed_error: dict) -> dict[str, Any]:
        """Fetch relevant files and build context for the fix generator."""
        try:
            repo = self.gh.get_repo(f"{owner}/{repo_name}")
        except GithubException as e:
            raise RuntimeError(f"Cannot access repo {owner}/{repo_name}: {e}")

        context = {
            "owner": owner,
            "repo_name": repo_name,
            "default_branch": repo.default_branch,
            "language": repo.language,
            "files": {},
            "tree_structure": [],
        }

        # Collect relevant file paths from stack trace
        target_files = self._extract_target_files(parsed_error)

        # Also add the directly referenced file
        if parsed_error.get("file"):
            target_files.insert(0, parsed_error["file"])

        # Deduplicate while preserving order
        seen = set()
        unique_files = []
        for f in target_files:
            normalized = self._normalize_path(f)
            if normalized not in seen:
                seen.add(normalized)
                unique_files.append(normalized)

        # Fetch file contents
        fetched = 0
        for filepath in unique_files[:self.MAX_FILES]:
            content = self._fetch_file(repo, filepath)
            if content is not None:
                context["files"][filepath] = content
                fetched += 1

        # If no files found, try to find them by name in the repo
        if not context["files"]:
            for filepath in unique_files[:3]:
                filename = filepath.split("/")[-1]
                found = self._search_file(repo, filename)
                if found:
                    context["files"][found["path"]] = found["content"]
                    fetched += 1
                    if fetched >= self.MAX_FILES:
                        break

        # Get basic tree structure for context
        try:
            tree = repo.get_git_tree(repo.default_branch, recursive=False)
            context["tree_structure"] = [
                entry.path for entry in tree.tree[:50]
            ]
        except GithubException:
            pass

        return context

    def _extract_target_files(self, parsed_error: dict) -> list[str]:
        """Extract relevant file paths from parsed error info."""
        files = []
        for frame in parsed_error.get("stack_trace", []):
            filepath = frame.get("file", "")
            if filepath and self._is_user_file(filepath):
                files.append(filepath)
        return files

    def _is_user_file(self, filepath: str) -> bool:
        """Check if a file path is a user file (not stdlib/node_modules/vendor)."""
        skip_patterns = [
            "node_modules/",
            "site-packages/",
            "vendor/",
            "/usr/lib/",
            "/usr/local/lib/",
            "node:",
            "<frozen",
            "runtime/",
            "/go/src/",
        ]
        return not any(pat in filepath for pat in skip_patterns)

    def _normalize_path(self, filepath: str) -> str:
        """Normalize a file path for repo lookup."""
        # Remove leading ./ or /
        filepath = re.sub(r"^[./]+", "", filepath)
        # Remove absolute path prefixes
        filepath = re.sub(r"^/[a-zA-Z]+/[^/]+/[^/]+/", "", filepath)
        return filepath

    def _fetch_file(self, repo, filepath: str) -> str | None:
        """Fetch a file's content from the repository."""
        try:
            file_content = repo.get_contents(filepath)
            if file_content.size > self.MAX_FILE_SIZE:
                return None
            return file_content.decoded_content.decode("utf-8", errors="replace")
        except GithubException:
            return None

    def _search_file(self, repo, filename: str) -> dict | None:
        """Search for a file by name in the repository."""
        try:
            results = self.gh.search_code(f"filename:{filename} repo:{repo.full_name}")
            for result in results[:1]:
                content = repo.get_contents(result.path)
                if content.size <= self.MAX_FILE_SIZE:
                    return {
                        "path": result.path,
                        "content": content.decoded_content.decode("utf-8", errors="replace"),
                    }
        except GithubException:
            pass
        return None
