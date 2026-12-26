"""Fail before BuildKit if the explicit notice allowlist or source copies drift.

This is a narrow source-context contract, not a general dockerignore matcher.
The subsequent actual Docker build and container smoke test verify effective
context contents and exact installed notice bytes with BuildKit.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify(root):
    rules = [
        line.strip() for line in (root / ".dockerignore").read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    required = ("LICENSE", "NOTICE", "python/", "python/LICENSE", "python/NOTICE")
    if not rules or rules[0] != "**":
        raise ValueError("expected deny-by-default Docker build context")
    for path in required:
        if rules.count("!" + path) != 1:
            raise ValueError(f"missing or duplicate explicit Docker context allowlist: {path}")
    for name in ("LICENSE", "NOTICE"):
        source = (root / name).read_bytes()
        if not source or source != (root / "python" / name).read_bytes():
            raise ValueError(f"missing or divergent project notice: {name}")


if __name__ == "__main__":
    verify(ROOT)
    print("Explicit Docker context notice allowlists and root/Python copies verified")
