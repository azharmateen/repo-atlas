"""Codebase analyzer - walks files, computes metrics."""

import os
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional


DEFAULT_IGNORE = {
    ".git", "__pycache__", "node_modules", ".next", "dist", "build",
    ".venv", "venv", ".eggs", ".tox", ".mypy_cache", ".pytest_cache",
    "target", "vendor", ".gradle", ".idea", ".vscode",
}

CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb",
    ".c", ".cpp", ".h", ".hpp", ".cs", ".swift", ".kt", ".scala",
    ".php", ".lua", ".sh", ".bash", ".zsh", ".fish",
    ".html", ".css", ".scss", ".less", ".vue", ".svelte",
    ".sql", ".graphql", ".gql",
    ".yaml", ".yml", ".toml", ".json", ".xml",
    ".md", ".txt", ".rst",
    ".r", ".R", ".jl", ".ex", ".exs", ".erl", ".hs", ".ml",
    ".dart", ".v", ".zig", ".nim",
}

# Patterns that indicate control flow branching (simple cyclomatic complexity proxy)
COMPLEXITY_PATTERNS = {
    ".py": [r"\bif\b", r"\belif\b", r"\bfor\b", r"\bwhile\b", r"\bexcept\b", r"\bwith\b", r"\band\b", r"\bor\b"],
    ".js": [r"\bif\b", r"\belse\s+if\b", r"\bfor\b", r"\bwhile\b", r"\bswitch\b", r"\bcatch\b", r"\bcase\b", r"\b\?\b", r"&&", r"\|\|"],
    ".ts": [r"\bif\b", r"\belse\s+if\b", r"\bfor\b", r"\bwhile\b", r"\bswitch\b", r"\bcatch\b", r"\bcase\b", r"\b\?\b", r"&&", r"\|\|"],
    ".go": [r"\bif\b", r"\bfor\b", r"\bswitch\b", r"\bselect\b", r"\bcase\b", r"&&", r"\|\|"],
    ".rs": [r"\bif\b", r"\bfor\b", r"\bwhile\b", r"\bloop\b", r"\bmatch\b", r"=>", r"&&", r"\|\|"],
    ".java": [r"\bif\b", r"\bfor\b", r"\bwhile\b", r"\bswitch\b", r"\bcatch\b", r"\bcase\b", r"\b\?\b", r"&&", r"\|\|"],
    ".rb": [r"\bif\b", r"\belsif\b", r"\bfor\b", r"\bwhile\b", r"\buntil\b", r"\brescue\b", r"\bwhen\b", r"\band\b", r"\bor\b"],
    ".c": [r"\bif\b", r"\bfor\b", r"\bwhile\b", r"\bswitch\b", r"\bcase\b", r"\b\?\b", r"&&", r"\|\|"],
    ".cpp": [r"\bif\b", r"\bfor\b", r"\bwhile\b", r"\bswitch\b", r"\bcase\b", r"\bcatch\b", r"\b\?\b", r"&&", r"\|\|"],
}


@dataclass
class FileMetrics:
    """Metrics for a single file."""

    path: str  # Relative path from project root
    directory: str  # Parent directory (neighborhood)
    filename: str
    extension: str
    loc: int = 0  # Lines of code (non-empty, non-comment)
    total_lines: int = 0
    complexity: int = 0  # Simple cyclomatic complexity estimate
    import_count: int = 0
    top_contributor: str = ""
    last_modified: str = ""
    size_bytes: int = 0

    @property
    def complexity_normalized(self) -> float:
        """Complexity as a 0-1 value for color mapping."""
        if self.loc == 0:
            return 0.0
        # Complexity per LOC, capped at 1.0
        return min(1.0, self.complexity / max(1, self.loc) * 5)


@dataclass
class DirectoryInfo:
    """Info about a directory (neighborhood)."""

    path: str
    file_count: int = 0
    total_loc: int = 0
    avg_complexity: float = 0.0


def analyze_codebase(root: Path) -> tuple[list[FileMetrics], list[DirectoryInfo]]:
    """Analyze a codebase and return file metrics and directory info."""
    root = root.resolve()
    files: list[FileMetrics] = []
    dir_files: dict[str, list[FileMetrics]] = {}

    is_git = (root / ".git").exists()

    for dirpath, dirnames, filenames in os.walk(root):
        # Filter ignored directories
        dirnames[:] = [d for d in dirnames if d not in DEFAULT_IGNORE]

        for filename in filenames:
            filepath = Path(dirpath) / filename
            ext = filepath.suffix.lower()

            if ext not in CODE_EXTENSIONS:
                continue

            try:
                stat = filepath.stat()
                if stat.st_size > 500_000:  # Skip files > 500KB
                    continue
                content = filepath.read_text(errors="replace")
            except (OSError, UnicodeDecodeError):
                continue

            rel_path = str(filepath.relative_to(root))
            parent_dir = str(filepath.parent.relative_to(root))
            if parent_dir == ".":
                parent_dir = "(root)"

            metrics = FileMetrics(
                path=rel_path,
                directory=parent_dir,
                filename=filename,
                extension=ext,
                size_bytes=stat.st_size,
            )

            # Count lines of code
            lines = content.splitlines()
            metrics.total_lines = len(lines)
            metrics.loc = sum(1 for line in lines if line.strip() and not _is_comment(line.strip(), ext))

            # Estimate complexity
            metrics.complexity = _estimate_complexity(content, ext)

            # Count imports
            metrics.import_count = _count_imports(content, ext)

            # Git blame info
            if is_git:
                blame_info = _get_git_info(filepath, root)
                metrics.top_contributor = blame_info.get("top_contributor", "")
                metrics.last_modified = blame_info.get("last_modified", "")

            files.append(metrics)

            if parent_dir not in dir_files:
                dir_files[parent_dir] = []
            dir_files[parent_dir].append(metrics)

    # Build directory info
    directories: list[DirectoryInfo] = []
    for dir_path, dir_file_list in dir_files.items():
        total_loc = sum(f.loc for f in dir_file_list)
        avg_cx = sum(f.complexity_normalized for f in dir_file_list) / max(1, len(dir_file_list))
        directories.append(DirectoryInfo(
            path=dir_path,
            file_count=len(dir_file_list),
            total_loc=total_loc,
            avg_complexity=avg_cx,
        ))

    return files, directories


def _is_comment(line: str, ext: str) -> bool:
    """Check if a stripped line is a comment."""
    if ext in (".py", ".rb", ".sh", ".bash", ".zsh", ".fish", ".yaml", ".yml", ".toml"):
        return line.startswith("#")
    elif ext in (".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".c", ".cpp", ".cs", ".swift", ".kt", ".scala", ".dart"):
        return line.startswith("//") or line.startswith("/*") or line.startswith("*")
    elif ext in (".html", ".xml"):
        return line.startswith("<!--")
    elif ext in (".css", ".scss", ".less"):
        return line.startswith("/*") or line.startswith("*")
    elif ext == ".lua":
        return line.startswith("--")
    elif ext in (".hs", ".sql"):
        return line.startswith("--")
    return False


def _estimate_complexity(content: str, ext: str) -> int:
    """Estimate cyclomatic complexity by counting branching keywords."""
    # Use language-specific patterns, fall back to generic
    patterns = COMPLEXITY_PATTERNS.get(ext)
    if not patterns:
        # Generic: count common branching constructs
        patterns = [r"\bif\b", r"\bfor\b", r"\bwhile\b", r"\bswitch\b", r"\bcatch\b", r"\bcase\b"]

    count = 1  # Base complexity
    for pattern in patterns:
        count += len(re.findall(pattern, content))
    return count


def _count_imports(content: str, ext: str) -> int:
    """Count import statements."""
    if ext == ".py":
        return len(re.findall(r"^\s*(?:import|from)\s+", content, re.MULTILINE))
    elif ext in (".js", ".ts", ".tsx", ".jsx"):
        return len(re.findall(r"^\s*import\s+", content, re.MULTILINE)) + len(re.findall(r"require\(", content))
    elif ext == ".go":
        return len(re.findall(r'"[^"]+/[^"]+"', content))
    elif ext == ".rs":
        return len(re.findall(r"^\s*use\s+", content, re.MULTILINE))
    elif ext == ".java":
        return len(re.findall(r"^\s*import\s+", content, re.MULTILINE))
    elif ext == ".rb":
        return len(re.findall(r"^\s*require\s+", content, re.MULTILINE))
    return 0


def _get_git_info(filepath: Path, root: Path) -> dict:
    """Get git blame info for a file."""
    try:
        # Get last modifier
        result = subprocess.run(
            ["git", "log", "-1", "--format=%an|%ai", "--", str(filepath)],
            capture_output=True, text=True, cwd=str(root), timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip():
            parts = result.stdout.strip().split("|")
            return {
                "top_contributor": parts[0] if len(parts) > 0 else "",
                "last_modified": parts[1][:10] if len(parts) > 1 else "",
            }

    except (subprocess.TimeoutExpired, OSError):
        pass

    return {"top_contributor": "", "last_modified": ""}
