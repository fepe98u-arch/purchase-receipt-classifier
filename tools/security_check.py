from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent

IGNORE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".tmp",
}

# Simple high-signal secret patterns for baseline scanning.
PATTERNS = [
    ("OpenAI key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("Google API key", re.compile(r"AIza[0-9A-Za-z\\-_]{20,}")),
    ("AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Private key block", re.compile(r"-----BEGIN (RSA|EC|OPENSSH|PRIVATE) KEY-----")),
]

SKIP_FILES = {
    ".env",
    ".env.example",
    "token.json",
    "credentials.json",
}


def should_skip(path: Path) -> bool:
    if any(part in IGNORE_DIRS for part in path.parts):
        return True
    if path.name in SKIP_FILES:
        return True
    return False


def scan_file(path: Path) -> list[tuple[int, str, str]]:
    findings: list[tuple[int, str, str]] = []
    try:
        content = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return findings

    for idx, line in enumerate(content.splitlines(), start=1):
        for label, pattern in PATTERNS:
            if pattern.search(line):
                findings.append((idx, label, line.strip()))
    return findings


def iter_files() -> list[Path]:
    result = []
    for path in ROOT.rglob("*"):
        if path.is_file() and not should_skip(path):
            result.append(path)
    return result


def main() -> int:
    risky = []
    for file_path in iter_files():
        for line_no, label, line in scan_file(file_path):
            risky.append((file_path.relative_to(ROOT), line_no, label, line))

    if not risky:
        print("[PASS] Security precheck found no obvious secret leaks.")
        return 0

    print("[FAIL] Potential secret leaks detected:")
    for rel_path, line_no, label, line in risky:
        print(f"- {rel_path}:{line_no} | {label} | {line}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
