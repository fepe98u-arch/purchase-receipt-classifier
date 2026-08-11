from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_PATHS = [
    ROOT / "workflows",
    ROOT / "tools",
    ROOT / ".tmp",
    ROOT / ".gitignore",
    ROOT / ".env",
    ROOT / "CLAUDE.md",
]

REQUIRED_GITIGNORE_ENTRIES = {
    ".env",
    "credentials.json",
    "token.json",
}


def check_required_paths() -> list[str]:
    errors = []
    for path in REQUIRED_PATHS:
        if not path.exists():
            errors.append(f"Missing required path: {path.relative_to(ROOT)}")
    return errors


def check_gitignore_rules() -> list[str]:
    gitignore = ROOT / ".gitignore"
    if not gitignore.exists():
        return ["Missing .gitignore file"]

    entries = {
        line.strip()
        for line in gitignore.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }

    missing = sorted(REQUIRED_GITIGNORE_ENTRIES - entries)
    return [f".gitignore missing rule: {item}" for item in missing]


def main() -> int:
    errors = []
    errors.extend(check_required_paths())
    errors.extend(check_gitignore_rules())

    if errors:
        print("[FAIL] Project health check failed")
        for err in errors:
            print(f"- {err}")
        return 1

    print("[PASS] Project health check passed")
    print("Required structure and security ignore rules are in place.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
