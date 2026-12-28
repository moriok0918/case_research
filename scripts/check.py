#!/usr/bin/env python3
"""Consistency check for the case_research skill repository."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FILES = [
    "SKILL.md",
    "skill.yaml",
    "README.md",
    "references/sites.md",
    "references/report-template.md",
    "scripts/check.py",
    "scripts/clients/coconala/client.py",
    "scripts/clients/coconala/README.md",
    "scripts/clients/crowdworks/client.py",
    "scripts/clients/crowdworks/README.md",
    "scripts/clients/levtech/client.py",
    "scripts/clients/levtech/README.md",
    "scripts/clients/lancers/client.py",
    "scripts/clients/lancers/README.md",
]

REQUIRED_SKILL_PHRASES = [
    "ココナラ",
    "クラウドワークス",
    "ランサーズ",
    "レバテック",
    "閲覧のみ",
    "ログイン・応募",
    "推測で数字を埋めない",
    "取得できなかった",
    "references/sites.md",
    "references/report-template.md",
]

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*\S+"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
]


def main() -> int:
    errors = []

    for rel in REQUIRED_FILES:
        if not (ROOT / rel).is_file():
            errors.append(f"missing file: {rel}")

    skill_yaml = ROOT / "skill.yaml"
    if skill_yaml.is_file():
        text = skill_yaml.read_text(encoding="utf-8")
        for field in ("name:", "title:", "description:", "include_in_prompt:"):
            if field not in text:
                errors.append(f"skill.yaml missing field: {field}")
        if 'name: "case_research"' not in text:
            errors.append("skill.yaml name is not case_research")
        if "include_in_prompt: false" not in text:
            errors.append("skill.yaml include_in_prompt is not false")

    skill_md = ROOT / "SKILL.md"
    if skill_md.is_file():
        text = skill_md.read_text(encoding="utf-8")
        for phrase in REQUIRED_SKILL_PHRASES:
            if phrase not in text:
                errors.append(f"SKILL.md missing phrase: {phrase}")

    for path in ROOT.rglob("*"):
        if path.is_file() and ".git" not in path.parts and path.suffix in {".md", ".yaml", ".py"}:
            text = path.read_text(encoding="utf-8", errors="ignore")
            for pattern in SECRET_PATTERNS:
                if pattern.search(text):
                    errors.append(f"possible secret in {path.relative_to(ROOT)}")

    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1

    print(f"OK: {len(REQUIRED_FILES)} required files, "
          f"{len(REQUIRED_SKILL_PHRASES)} required phrases, no secrets found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
