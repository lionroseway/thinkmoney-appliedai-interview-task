"""Redact secrets and personal paths from agent session exports before committing them.

    uv run python scripts/redact.py scratch/sessions/            # rewrites files in place
    uv run python scripts/redact.py scratch/sessions/ --check    # exit 1 if anything would change

It is a safety net, not a guarantee: skim what you commit.
"""

import argparse
import re
import sys
from pathlib import Path

PATTERNS = [
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"), "[REDACTED_ANTHROPIC_KEY]"),
    (re.compile(r"sk-[A-Za-z0-9_-]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"(?i)\b(api[_-]?key|token|secret|password)(\"?\s*[:=]\s*\"?)[^\s\"',]{8,}"), r"\1\2[REDACTED]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{20,}"), "Bearer [REDACTED]"),
    (re.compile(r"/(Users|home)/[^/\s\"']+"), r"/\1/[user]"),
    (re.compile(r"C:\\\\Users\\\\[^\\\\\s\"']+"), r"C:\\\\Users\\\\[user]"),
    (re.compile(r"\b[\w.+-]+@(?!email\.com|example\.com|anthropic\.com)[\w-]+\.[\w.-]+\b"), "[REDACTED_EMAIL]"),
]


def redact(text: str) -> str:
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(args.path)
    changed = []
    for file in ([root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())):
        try:
            original = file.read_text()
        except UnicodeDecodeError:
            continue
        cleaned = redact(original)
        if cleaned != original:
            changed.append(file)
            if not args.check:
                file.write_text(cleaned)
    for file in changed:
        print(("would redact: " if args.check else "redacted: ") + str(file))
    return 1 if args.check and changed else 0


if __name__ == "__main__":
    sys.exit(main())
