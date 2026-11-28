#!/usr/bin/env python3
"""divide's CI policy: which checks a change needs, and whether they all passed.

Three commands, used by .github/workflows/tests.yml (standard library only):

    ci_policy.py classify --base SHA --head SHA --tested SHA   # writes docs_only=, fast_forward=
    ci_policy.py gate                                           # NEEDS (toJSON(needs)), EVENT
    ci_policy.py docs [ROOT]                                    # the documentation checks

The rules:
- A pull request is *documentation-only* when every path it changes is in DOCS_ONLY,
  the old and the new path of a rename alike. Anything else, an empty diff, or any
  doubt (git failing, a path that cannot be read) means the full test matrix:
  classification fails closed.
- ``ci-ok`` passes only on explicit results: every job that applies must be
  ``success``; the test matrix may be ``skipped`` only on a documentation-only pull
  request. A missing, failed, cancelled or unexpected result fails it.
- On a pull request the head must contain its base (a fast-forward), so the tree the
  checks ran on (GitHub's merge commit) is the tree of the commit pushed to main.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

DOCS_ONLY = ("docs/",)  # path prefixes a documentation-only pull request may touch


# ------------------------------------------------------------------ classify
def changed_paths(base: str, tested: str, cwd: str | None = None) -> list[str] | None:
    """Every path that differs between the base and the tested tree; a rename gives
    both its old and its new path (no rename detection). None when git fails."""
    try:
        out = subprocess.run(
            ["git", "-c", "core.quotepath=off", "diff", "--name-only", "--no-renames", "-z", base, tested],
            cwd=cwd, capture_output=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    try:
        return [p for p in out.decode("utf-8").split("\0") if p]
    except UnicodeDecodeError:
        return None


def docs_only(paths: list[str] | None) -> bool:
    """True only for a non-empty list of paths all under DOCS_ONLY (fail closed)."""
    if not paths:
        return False
    return all(p.startswith(DOCS_ONLY) and ".." not in p.split("/") for p in paths)


def is_ancestor(base: str, head: str, cwd: str | None = None) -> bool:
    try:
        return subprocess.run(["git", "merge-base", "--is-ancestor", base, head], cwd=cwd).returncode == 0
    except OSError:
        return False


def same_tree(a: str, b: str, cwd: str | None = None) -> bool:
    try:
        trees = [subprocess.run(["git", "rev-parse", f"{x}^{{tree}}"], cwd=cwd, capture_output=True,
                                text=True, check=True).stdout.strip() for x in (a, b)]
    except (OSError, subprocess.CalledProcessError):
        return False
    return trees[0] == trees[1] and bool(trees[0])


# ---------------------------------------------------------------------- gate
def gate(event: str, needs: dict) -> list[str]:
    """What keeps ``ci-ok`` from passing (empty: it passes)."""
    problems: list[str] = []

    def result(job: str) -> str:
        return str((needs.get(job) or {}).get("result", "missing"))

    def output(job: str, key: str) -> str:
        return str(((needs.get(job) or {}).get("outputs") or {}).get(key, ""))

    if result("changes") != "success":
        problems.append(f"changes: {result('changes')}")
    if result("docs") != "success":
        problems.append(f"docs: {result('docs')}")
    pr = event == "pull_request"
    docs = output("changes", "docs_only") == "true" and pr  # anything but an explicit "true" is code
    tests = result("tests")
    if docs:
        if tests not in ("skipped", "success"):
            problems.append(f"tests: {tests} (documentation-only: skipped expected)")
    elif tests != "success":
        problems.append(f"tests: {tests} (this change needs the full matrix)")
    if pr:
        if result("release-note") != "success":
            problems.append(f"release-note: {result('release-note')}")
        if output("changes", "fast_forward") != "true":
            problems.append("the head does not contain its base: rebase it onto main, so the tree tested is the commit pushed")
    return problems


# ---------------------------------------------------------------------- docs
LINK = re.compile(r"(?<!!)\[(?:[^\]\\]|\\.)*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")


def slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower case, punctuation dropped, spaces to hyphens."""
    text = re.sub(r"<[^>]+>", "", heading)  # inline HTML
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)  # links: their text
    text = text.replace("`", "").strip().lower()
    text = "".join(c for c in text if c.isalnum() or c in " -_" or unicodedata.category(c).startswith("M"))
    return text.replace(" ", "-")


def _prose(lines: list[str]) -> tuple[list[tuple[int, str]], str]:
    """The lines outside fenced code blocks, numbered, and what is wrong with the fences ("" if nothing)."""
    out, fence, opened = [], None, 0
    for n, line in enumerate(lines, 1):
        m = FENCE.match(line)
        if fence is None and m:
            fence, opened = m.group(2), n
            continue
        if fence is not None:
            if m and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence) and not m.group(3).strip():
                fence = None
            continue
        out.append((n, line))
    return out, (f"line {opened}: code fence {fence} never closed" if fence is not None else "")


def anchors(text: str) -> set[str]:
    seen: dict[str, int] = {}
    found = set(re.findall(r"<a\s+(?:name|id)=\"([^\"]+)\"", text))
    for _, line in _prose(text.splitlines())[0]:
        m = re.match(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$", line)
        if not m:
            continue
        base = slug(m.group(1))
        n = seen.get(base, 0)
        seen[base] = n + 1
        found.add(base if n == 0 else f"{base}-{n}")
    return found


def check_docs(root: Path, files: list[Path] | None = None) -> list[str]:
    """Problems in the documentation: encoding, unclosed fences, relative links and
    anchors that lead nowhere. Offline: external links are not fetched."""
    root = root.resolve()
    files = files if files is not None else sorted((root / "docs").rglob("*.md"))
    problems: list[str] = []
    cache: dict[Path, set[str]] = {}

    def anchors_of(p: Path) -> set[str]:
        if p not in cache:
            cache[p] = anchors(p.read_text(encoding="utf-8"))
        return cache[p]

    for f in files:
        rel = f.relative_to(root).as_posix()
        raw = f.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            problems.append(f"{rel}: not UTF-8 ({exc})")
            continue
        bad = sorted({hex(ord(c)) for c in text if unicodedata.category(c) == "Cc" and c not in "\n\t\r"})
        if bad:
            problems.append(f"{rel}: control characters {', '.join(bad)}")
        prose, fences = _prose(text.splitlines())
        if fences:
            problems.append(f"{rel}: {fences}")
        for n, line in prose:
            for target in LINK.findall(re.sub(r"`[^`]*`", "", line)):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):  # http:, mailto:, ...
                    continue
                path, _, frag = target.partition("#")
                dest = (f.parent / path).resolve() if path else f
                if path and not str(dest).startswith(str(root)):
                    problems.append(f"{rel}:{n}: {target}: outside the repository")
                    continue
                if not dest.exists():
                    problems.append(f"{rel}:{n}: {target}: no such file")
                    continue
                if frag and dest.suffix == ".md" and frag not in anchors_of(dest):
                    problems.append(f"{rel}:{n}: {target}: no heading #{frag}")
    return problems


# ----------------------------------------------------------------------- CLI
def _output(**values: str) -> None:
    lines = "".join(f"{k}={v}\n" for k, v in values.items())
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(lines)
    sys.stdout.write(lines)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv.pop(0) if argv else ""
    if cmd == "classify":
        args = dict(zip(argv[::2], argv[1::2]))
        base, head, tested = args.get("--base", ""), args.get("--head", ""), args.get("--tested", "")
        if not (base and head and tested):  # not a pull request, or something is missing: the full matrix
            _output(docs_only="false", fast_forward="false")
            return 0
        paths = changed_paths(base, tested)
        print("changed:", *(paths if paths is not None else ["<git failed>"]), sep="\n  ")
        ff = is_ancestor(base, head) and same_tree(head, tested)
        _output(docs_only="true" if docs_only(paths) else "false", fast_forward="true" if ff else "false")
        return 0
    if cmd == "gate":
        try:
            needs = json.loads(os.environ.get("NEEDS", ""))
        except ValueError:
            needs = {}
        problems = gate(os.environ.get("EVENT", ""), needs if isinstance(needs, dict) else {})
        print(json.dumps(needs, indent=1))
        for p in problems:
            print(f"::error title=ci-ok::{p}")
        print("ci-ok: " + ("FAILED" if problems else "every check that applies passed"))
        return 1 if problems else 0
    if cmd == "docs":
        problems = check_docs(Path(argv[0] if argv else "."))
        for p in problems:
            print(f"::error title=docs::{p}")
        print(f"docs: {len(problems)} problem(s)")
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
