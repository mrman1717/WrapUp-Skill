"""Check the Wrapup release payload locally, optionally writing a new ZIP."""
import argparse
import io
import json
import tarfile
import os
from pathlib import Path
import re
import socket
import sys
import zipfile

from skill.qdrant_memory import SECRET_PATTERNS

ROOT = Path(__file__).resolve().parent
# No globs. A new file needs explicit review before it can ship.
FILES = (
    "package.json", "bin/wrapup-skill.cjs", "SECURITY.md",
    "README.md", "LICENSE", "install.ps1", "install_claude_hooks.py",
    "skill/README.md", "skill/SKILL.md", "skill/qdrant_memory.py",
    "scheduled-backup/README.md", "scheduled-backup/install-backup-task.ps1",
    "scheduled-backup/wrapup-backup.ps1",
)
NPM_FILES = frozenset(("package.json", "bin/wrapup-skill.cjs", "LICENSE", "README.md",
                       "SECURITY.md", "skill/SKILL.md", "skill/README.md", "skill/qdrant_memory.py"))
RULES = (
    ("user directory", r"/(?:home|Users)/(?!example\b|me\b|<)[\w.-]+"),
    ("network share", r"(?<![:/])//(?!server/share\b)[\w.-]+/[\w.$-]+"),
    ("drive path", r"\b[a-z]:/(?!/|Users/(?:example|me)/|Projects(?:[=\s\"']|$)|path/to/|"
                   r"Backups/Wrapup(?:[\"'\x60]|$)|Program Files\b|\.{3}/|[)\s])"),
    ("local path", r"/(?:mnt|media|Volumes|srv|private|opt|var|tmp|root)/[\w.-]+"),
    ("email address", r"[\w.+-]+@[\w.-]+\.[a-z]{2,}\b"),
    ("private network", r"\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2,3}\b"
                        r"|\b[\w.-]+\.(?:lan|local|internal|corp)\b"),
    ("embedded login", r"://[^/\s]+:[^/\s]+@"),
    ("machine setting", r"""\bWRAPUP_(?:BACKUP_DIR|NOTES_DIR|QDRANT_URL|OLLAMA_URL)\s*=\s*['"]?[\w./~]"""),
    ("backup or export", r"\bwrapup-(?:backup|export)-\d{4}[\d-]*\.(?:zip|json)\b"),
)
CHECKS = tuple((label, re.compile(pattern, re.I)) for label, pattern in RULES)


def normalized(text):
    return re.sub(r"\\{2,}", lambda m: "//" if len(m[0]) >= 4 else "/", text).replace("\\", "/").casefold()


def private_terms():
    # Optional private fingerprints stay outside the repository and archive.
    path = Path.home() / ".wrapup" / "private-terms.txt"
    terms = [os.getenv(key, "") for key in ("WRAPUP_BACKUP_DIR", "WRAPUP_NOTES_DIR")]
    for value in (socket.gethostname(), os.getenv("USERDOMAIN", ""), Path.home().name):
        if len(value) >= 3 and value.casefold() not in {"user", "root", "runner", "admin", "localhost", "test"}:
            terms.append(value)
    if path.exists():
        terms.extend(path.read_text(encoding="utf-8-sig").splitlines())
    return {normalized(t.strip()) for t in terms if t.strip()}


def findings(name, data, terms):
    text = data.decode("utf-8-sig")
    if "\0" in text:
        yield f"{name}: binary data"
        return
    for number, line in enumerate(text.splitlines(), 1):
        location = f"{name}:{number}"
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                yield f"{location}: {label}"
        clean = normalized(line)
        # Ordinary UNC paths have two leading backslashes, escaped ones have four.
        for label, pattern in CHECKS:
            if pattern.search(clean) or pattern.search(line.replace("\\", "/")):
                yield f"{location}: {label}"
        if any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", clean) for term in terms):
            yield f"{location}: private local value"


NUMBER = r"(?:0|[1-9][0-9]*)"
VERSION_LINE = re.compile(rf'^  version: "({NUMBER}\.{NUMBER}\.{NUMBER})"$', re.M)


def version_label(version):
    return f"**Version {version}**"


def package_version(payload):
    skill = payload["skill/SKILL.md"].decode("utf-8-sig").replace("\r\n", "\n")
    header, end, _ = skill.partition("\n---\n")
    versions = VERSION_LINE.findall(header)
    if not end or not header.startswith("---\n") or len(versions) != 1:
        raise ValueError("Expected one stable MAJOR.MINOR.PATCH version in skill/SKILL.md front matter")
    version = versions[0]
    if json.loads(payload["package.json"]).get("version") != version:
        raise ValueError("package.json version must match skill/SKILL.md")
    labels = re.findall(r"\*\*Version [^*\r\n]+\*\*", payload["README.md"].decode("utf-8-sig"))
    if labels != [version_label(version)]:
        raise ValueError("README.md version must match skill/SKILL.md")
    return version


def next_version(version, level):
    parts = list(map(int, version.split(".")))
    index = ("major", "minor", "patch").index(level)
    parts[index] += 1
    parts[index + 1:] = [0] * (2 - index)
    return ".".join(map(str, parts))


def bump(root, payload, level):
    old = package_version(payload)
    new = next_version(old, level)
    replacements = {
        "package.json": ('"version": "{}"', old, new),
        "skill/SKILL.md": ('  version: "{}"', old, new),
        "README.md": ("{}", version_label(old), version_label(new)),
    }
    updated = payload.copy()
    for name, (template, before, after) in replacements.items():
        updated[name] = payload[name].replace(template.format(before).encode(), template.format(after).encode(), 1)
    package_version(updated)
    for name in replacements:
        (root / name).write_bytes(updated[name])
    print(f"Wrapup {old} -> {new}")


def checked_payload(root, terms):
    """Only archive the exact bytes inspected. Never copy source file metadata."""
    issues = []
    payload = {}
    for name in FILES:
        path = root / name
        if path.resolve(strict=True) != path or not path.is_file():
            raise ValueError(f"{name}: expected a regular file without links")
        data = path.read_bytes()
        issues.extend(findings(name, data, terms))
        payload[name] = data
    if issues:
        raise ValueError("\n".join(issues))
    package_version(payload)
    return payload


def checked_package(payload):
    """Build from the same in-memory files that passed the privacy and version checks."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in payload.items():
            archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(buffer) as archive:
        if archive.namelist() != list(FILES) or any(archive.read(n) != payload[n] for n in FILES):
            raise ValueError("archive verification failed")
    return buffer.getvalue()


def verify_npm(archive, payload):
    expected = {"package/" + name: payload[name] for name in NPM_FILES}
    with tarfile.open(archive, "r:gz") as tar:
        for item in tar:
            data = expected.pop(item.name, None)
            if (data is None or not item.isfile() or item.size != len(data)
                    or tar.extractfile(item).read() != data):
                raise ValueError("Unapproved or mismatched npm file")
    if expected:
        raise ValueError("Incomplete npm tarball")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--npm", type=Path, help="verify a packed npm archive against reviewed source")
    action.add_argument("--bump", choices=("patch", "minor", "major"), help="advance the skill and README together")
    action.add_argument("--version", action="store_true", help="print the verified project version")
    action.add_argument("--build", nargs="?", const="", metavar="PATH", help="write Wrapup-X.Y.Z.zip")
    args = parser.parse_args()
    try:
        payload = checked_payload(ROOT, private_terms())
        version = package_version(payload)
        if args.npm:
            verify_npm(args.npm, payload)
            print(f"Verified {len(NPM_FILES)} npm files for {version}")
            return 0
        if args.version:
            print(version)
            return 0
        if args.bump:
            bump(ROOT, payload, args.bump)
            return 0
        package = checked_package(payload)
        if args.build is not None:
            filename = f"Wrapup-{version}.zip"
            output = Path(args.build or filename)
            if output.name != filename:
                raise ValueError(f"Expected archive name {filename}")
            with output.open("xb") as stream:
                stream.write(package)
    except FileExistsError:
        print("Release blocked. Choose a new output filename.", file=sys.stderr)
        return 1
    except (OSError, UnicodeError, zipfile.BadZipFile) as exc:
        print(f"Release blocked. File check failed ({type(exc).__name__}).", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Release blocked.\n{exc}", file=sys.stderr)
        return 1
    print(f"Wrapup {version} passed privacy checks for {len(FILES)} files."
          + (f" Created {filename}." if args.build is not None else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
