"""Offline distribution tests using only synthetic files."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import tarfile
import unittest
from unittest.mock import patch
import zipfile

import release


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for filename in release.FILES:
            path = self.root / filename
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"safe\n")
        (self.root / "skill/SKILL.md").write_bytes(b'---\nmetadata:\n  version: "1.2.9"\n---\n')
        (self.root / "README.md").write_bytes(b"**Version 1.2.9**\n")
        (self.root / "package.json").write_bytes(b'{"version": "1.2.9"}')

    def test_bump_levels(self):
        self.assertEqual(release.next_version("1.2.9", "patch"), "1.2.10")
        self.assertEqual(release.next_version("1.2.9", "minor"), "1.3.0")
        self.assertEqual(release.next_version("1.2.9", "major"), "2.0.0")
        with contextlib.redirect_stdout(io.StringIO()):
            release.bump(self.root, release.checked_payload(self.root, set()), "patch")
        self.assertEqual(release.package_version(release.checked_payload(self.root, set())), "1.2.10")

    def test_invalid_or_inconsistent_version(self):
        payload = release.checked_payload(self.root, set())
        with self.assertRaisesRegex(ValueError, "package.json"):
            release.package_version({**payload, "package.json": b'{"version":"1.0.0"}'})
        for invalid in ("1.02.9", "1.2", "1.2.10", "v1.2.9", "1.2.9-beta"):
            skill = payload["skill/SKILL.md"].replace(b"1.2.9", invalid.encode())
            with self.assertRaises(ValueError):
                release.package_version({**payload, "skill/SKILL.md": skill})

    def test_privacy_rules_and_redaction(self):
        for sample in [
            "C:/Users/Person/docs", "/home/person/work", "/Users/person/work",
            r"Q:\Dept\Backups", r"\\example-host\share\backups", r"\\\\example-host\\share",
            "person@example.org", "10.20.30.40", "host.internal", "/mnt/archive/data",
            "WRAPUP_BACKUP_DIR=custom", "password=" + "1" * 12, "ghp_" + "a" * 36,
            "wrapup-backup-20261201-020000.zip", "confidential customer", "x\0y",
        ]:
            with self.subTest(sample=sample):
                issues = list(release.findings("file", sample.encode(), {"confidential customer"}))
                self.assertTrue(issues)
                self.assertNotIn(sample, str(issues))

    def test_allowlist_only(self):
        self.assertIn("LICENSE", release.FILES)
        self.assertIn("skill/SKILL.md", release.FILES)
        for extra in (".env", ".git/config", "handoffs/private.md", "skill/private.json",
                      "scheduled-backup/backup.zip", "notes/personal.md", ".claude/settings.json"):
            path = self.root / extra
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"private")
        data = release.checked_package(release.checked_payload(self.root, set()))
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(archive.namelist(), list(release.FILES))
            for name in archive.namelist():
                self.assertEqual(archive.read(name), (self.root / name).read_bytes())

    def test_npm_tarball_rejects_extra_missing_and_modified_files(self):
        payload = release.checked_payload(self.root, set())
        files = {name: payload[name] for name in release.NPM_FILES}
        target = self.root / "release.tgz"

        def check(entries):
            with tarfile.open(target, "w:gz") as archive:
                for name, data in entries.items():
                    item = tarfile.TarInfo("package/" + name)
                    item.size = len(data)
                    archive.addfile(item, io.BytesIO(data))
            release.verify_npm(target, payload)

        check(files)
        for invalid in ({}, {**files, ".env": b"extra"}, {**files, "LICENSE": b"wrong"}):
            with self.assertRaises(ValueError):
                check(invalid)

    def test_build_blocks_leaks_and_overwrites(self):
        output = self.root / "Wrapup-1.2.9.zip"
        doc = self.root / "README.md"
        errors = io.StringIO()
        with patch.object(release, "ROOT", self.root), patch.object(release, "private_terms", return_value=set()), \
                patch.object(sys, "argv", ["release.py", "--build", str(output)]), \
                contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
            doc.write_bytes(b"safe\n/home/someperson/secrets\n")
            self.assertEqual(release.main(), 1)
            self.assertFalse(output.exists())
            self.assertIn("README.md:2", errors.getvalue())
            self.assertNotIn("someperson", errors.getvalue())
            doc.write_bytes(b"**Version 1.2.9**")
            with patch.object(sys, "argv", ["release.py", "--build", str(self.root / "Wrapup-1.2.8.zip")]):
                self.assertEqual(release.main(), 1)
            self.assertEqual(release.main(), 0)
            original = output.read_bytes()
            doc.write_bytes(b"**Version 1.2.9** different")
            self.assertEqual(release.main(), 1)
            self.assertEqual(output.read_bytes(), original)

    def test_missing_file_blocks_build(self):
        (self.root / "install.ps1").unlink()
        with self.assertRaises(FileNotFoundError):
            release.checked_payload(self.root, set())
