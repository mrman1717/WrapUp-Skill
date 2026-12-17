import unittest
from unittest.mock import patch

import public_check as check


class PublicCheck(unittest.TestCase):
    def test_only_reviewed_paths(self):
        for name in (".env", "handoffs/session.md", "notes/plan.md", "archive.zip", "skill/extra.py"):
            with self.assertRaises(ValueError):
                check.check_paths([name])

    def test_private_term_and_credential_redacted(self):
        for sample in (b"private-site", b"Bearer " + b"q" * 32):
            with self.assertRaises(ValueError) as exc:
                check.scan("test_release.py", sample, {"private-site"})
            self.assertNotIn(sample.decode(), str(exc.exception))

    def test_private_git_email(self):
        data = b"author dev <person" + b"@example.org> 0 +0000\n\nTest"
        with patch.object(check, "git", return_value=data), self.assertRaises(ValueError):
            check.metadata("id", "commit", set())

    def test_deleted_secret_in_previous_commit(self):
        tip = "a" * 40
        def mock_git(command, *args):
            if command == "rev-parse":
                return b"false"
            if command == "rev-list":
                return b"current\nprevious"
            if command == "ls-tree":
                return b"" if args[-1] == "current" else b"100644 blob data\tREADME.md\0"
            if args[0] == "-t":
                return b"commit"
            return b"private-site" if args[0] == "blob" else b"\n\nTest"

        with patch.object(check, "git", side_effect=mock_git), self.assertRaisesRegex(ValueError, "private local"):
            check.history([tip], {"private-site"})
