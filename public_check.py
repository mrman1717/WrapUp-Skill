"""Audit the public source, Git snapshots and release metadata without printing secrets."""
import argparse
import hashlib
import re
import subprocess
import sys

import release

ROOT = release.ROOT
PUBLIC = frozenset(release.FILES) | {
    ".gitignore", ".gitattributes", ".githooks/pre-push", ".github/workflows/checks.yml",
    "AGENTS.md", "SECURITY.md", "CONTRIBUTING.md", "RELEASING.md",
    "release.py", "test_release.py", "skill/test_qdrant_memory.py",
    "public_check.py", "test_public_check.py", "test_cli.cjs",
}
# Only these reviewed synthetic fixture lines are exempt. An edit changes the digest.
FIXTURES = {
    "test_release.py": {
        "995dd4af742d85c8bd124d5f0145befee6fa02a7c8173759b074b932b3b22815",
        "26385d3980ed9525fe0d8b6434a26b9cb5b4e148b28fbe048f510f5e5392e07b",
        "3dd52d21007a7461fc93d5ab21a19299862308d585a56fab1af1bb19835828b3",
        "524f2508a63e630e097a3f6161fc7c857b7cfb0d08dd9ac766b0b3c62b49ace7",
        "1ba1f750389983009c8bbc47c094a690bcd8bcde6ea6dd40b1e76b7272ac1941",
        "79325826ee8373207329c65073bec59513ea526f68cc56a30016a275c044c018",
    },
    "skill/test_qdrant_memory.py": {
        "ea66b58476702e45d3f70d039cc64c8b0e774e6b9996224bff59bf39b1ddd794",
        "2d7fc16c39cc6539692c42b06a902cbf6d7265738b920f2cbfacb1282aefdec6",
        "593e3210be6dee90e24069de284a120b3df68250933f3a7a89005d35e71509ad",
        "ac779d5399a8157c5e235c14985b0cfb396c0c43f2358e7e15454b94e2d59dae",
        "520179ece17e66647273955a3f68e0f24b8d5f19cc09e03cd47bed737d4e504c",
        "4fdfbf46ed7109e690fb1ef4b9b7457b525c80313e4b0fb3072c37aab8028ba9",
        "c516be7651496aed1fb51ef7c9ddf35e477079a08bace9bfaf28427ba16e2e30",
        "c80982e4916800e528c3eea49929d0a29847a4fb188d962aba1293b477f0bc94",
        "ab82758fd8bc5bdb5490c622816d43d10cebcb7432e671535a9f071168b28377",
        "a6526f9544206443624d13a330d658f06ff0b4b77a6281ea135d37e53a9d77b9",
        "ddd8023c91e83a3044f4e4f0c71d3a601304ceae80a239c4f2e8481fe7bfe127",
        "ee8e9d7eb5aedd7faca4a52f9053c971fd7c42702fa45c7ec66066faf400a90b",
        "b0ac018b449cb19a6b58028617f5718e5d36eda2fdb731a3fb5a402ae923d7eb",
        "2a75317ca5d7c351c6dd2e49f00682d54b4db73503a83dd8397b20551a1891bd",
    },
}
EXTRA = re.compile(
    r"(?i)\b(?:gh[oprsu]_|github_pat_|glpat-|sk-|npm_|xox[baprs]-)[\w-]{16,}"
    r"|(?:bearer|basic)\s+[a-z0-9+/._=-]{16,}|-----BEGIN [^-]*PRIVATE KEY-----"
    r"""|["'](?:password|access_token|api_key|secret)["']\s*:\s*["'][^"']{8,}"""
)
NOREPLY = re.compile(rb"(?:[\w.+-]+@users\.noreply\.github\.com|noreply@github\.com)$", re.I)


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT)


def scan(name, data, terms):
    if len(data) > 2_000_000 or b"\0" in data:
        raise ValueError(f"{name}: binary or oversized file")
    lines = data.splitlines(keepends=True)
    if name in FIXTURES:
        lines = [b"\n" if hashlib.sha256(line.rstrip(b"\r\n")).hexdigest() in FIXTURES[name]
                 else line for line in lines]
    clean = b"".join(lines)
    problems = list(release.findings(name, clean, terms))
    if EXTRA.search(clean.decode("utf-8-sig")):
        problems.append(f"{name}: possible credential")
    if problems:
        raise ValueError("\n".join(problems))


def check_paths(names):
    if set(names) - PUBLIC:
        raise ValueError("Unreviewed path found. Inspect git status and the public file list.")


def working_tree(terms):
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0")
    check_paths(filter(None, names))
    for name in sorted(PUBLIC):
        path = ROOT / name
        if path.resolve(strict=True) != path or not path.is_file():
            raise ValueError(f"{name}: missing or linked file")
        scan(name, path.read_bytes(), terms)
    release.checked_payload(ROOT, terms)


def metadata(oid, kind, terms):
    header, _, message = git("cat-file", kind, oid).partition(b"\n\n")
    for line in header.splitlines():
        if line.startswith((b"author ", b"committer ", b"tagger ")):
            user, _, rest = line.rpartition(b"<")
            if not NOREPLY.fullmatch(rest.partition(b">")[0]):
                raise ValueError("Use a GitHub no-reply email for commits and tags")
            scan("Git identity", user, terms)
        elif line.startswith(b"tag "):
            scan("Tag name", line, terms)
    scan("Git message", message, terms)


def history(tips, terms):
    if not tips:
        return
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("Fetch the complete history before checking it")
    for tip in tips:
        if not re.fullmatch(r"[0-9a-f]{40,64}", tip):
            raise ValueError("Invalid object ID")
        kind = git("cat-file", "-t", tip).strip()
        if kind == b"tag":
            metadata(tip, "tag", terms)
            if not git("cat-file", "tag", tip).splitlines()[1] == b"type commit":
                raise ValueError("Only tags on commits are supported")
        elif kind != b"commit":
            raise ValueError("Only commits and release tags may be pushed")
    seen = set()
    for commit in git("rev-list", *tips).decode().splitlines():
        metadata(commit, "commit", terms)
        for entry in git("ls-tree", "-rz", commit).split(b"\0"):
            if not entry:
                continue
            fields, name = entry.decode().split("\t", 1)
            mode, kind, oid = fields.split()
            check_paths([name])
            if kind != "blob" or mode not in ("100644", "100755"):
                raise ValueError("Links and submodules are not allowed")
            if (name, oid) not in seen:
                scan(name, git("cat-file", "blob", oid), terms)
                seen.add((name, oid))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pre-push", action="store_true")
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    terms = release.private_terms()
    if args.pre_push:
        tips = []
        for line in sys.stdin:
            _, oid, ref, _ = line.split()
            scan("Remote ref", ref.encode(), terms)
            if oid.strip("0"):
                tips.append(oid)
        history(tips, terms)
    elif args.history:
        tags = git("for-each-ref", "--format=%(objectname)", "refs/tags").decode().splitlines()
        history([git("rev-parse", "HEAD").decode().strip(), *tags], terms)
    else:
        working_tree(terms)
    print("Public source check passed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, UnicodeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Public check failed ({type(exc).__name__})")
    except ValueError as exc:
        sys.exit(str(exc))
