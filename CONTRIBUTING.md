# Contributing to Wrapup

Open an issue describing the use case or submit a focused pull request. Use [private reporting](SECURITY.md) for security issues. Contributions are licensed under Apache-2.0.

1. Fork and clone the public repository. Use your GitHub username and the no-reply email shown in GitHub's email settings for this checkout.
2. Run `git config --local core.hooksPath .githooks` after reviewing the hook. It checks outgoing commits before a push. Use Python 3.8+ with a `python` or `python3` command.
3. Edit the shared source in `skill/`. Keep agent differences in the installer and conditional sections. Include a regression test and user documentation for behaviour changes.
4. Use only synthetic test data. Never submit handoffs, local agent settings, transcripts, screenshots with private details, database snapshots or backup archives. Check `git diff --cached` before committing.
5. Run the checks below from the repository root. Add any intentional new source paths to the public file list for review. Use `python public_check.py --history` to check your local commits.

```sh
python -m unittest discover -s skill
python -m unittest test_release test_public_check
npm test
python release.py
python public_check.py
```

The tests use temporary files and simulated services. No running Qdrant or Ollama instance is needed. For an installer preview use `pwsh -File install.ps1 -DryRun`.

Maintainers can follow the [release checklist](RELEASING.md).
