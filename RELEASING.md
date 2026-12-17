# Publishing a release

## Prepare the public checkout

Use a dedicated clone of the public repository. Keep private work in a separate repository. Never add a private remote to the public clone, merge unrelated histories or push a mirror. Transfer only the reviewed source changes, without commit metadata. Keep public documentation, sanitised fixtures and release safeguards intact. Inspect the diff for personal information, customer examples, hostnames and machine settings.

Configure your repository-local Git identity with your public username and GitHub no-reply address. Review and enable the pre-push check with `git config --local core.hooksPath .githooks`. Store any extra private names or hostnames in `~/.wrapup/private-terms.txt`, one per line, outside the repository. The check cannot detect every kind of sensitive information.

## npm package

The version bump updates package.json, SKILL.md and README.md together. Run `npm test` and `npm pack --ignore-scripts`. Verify the resulting file with `python release.py --npm wrapup-skill-X.Y.Z.tgz`. Test that tarball with npx in a temporary home. Use `npm publish ./wrapup-skill-X.Y.Z.tgz --access public --ignore-scripts` only after reviewing the exact package, confirming registry ownership and passing CI. Verify the published integrity hash and test npx against the published version. Never commit credentials or a local npm configuration.

## Prepare a release

1. Start on an up-to-date main branch. Review existing tags and run `python release.py --version`. Once per release, run `python release.py --bump patch` for documentation or fixes, `--bump minor` for compatible new functionality or `--bump major` for breaking changes.
2. Run the checks in CONTRIBUTING.md. Inspect `git status --short`, stage only approved files, review the staged diff and commit. Run `python public_check.py --history` and `python release.py --build` from a clean tree. Review the ZIP contents and dry-run the extracted installer.
3. Copy the verified versioned npm tarball to `wrapup-skill.tgz` for the stable GitHub download URL. Verify both files have the same SHA-256. Substitute the verified version below. Use an annotated tag and publish the checked ZIP only after the GitHub checks pass.

```sh
git tag -a vX.Y.Z -m "Wrapup X.Y.Z"
git push --atomic origin main refs/tags/vX.Y.Z
gh release create vX.Y.Z Wrapup-X.Y.Z.zip wrapup-skill.tgz --verify-tag --title "Wrapup vX.Y.Z" --notes-file PATH_TO_REVIEWED_NOTES
```

4. Verify the tag commit, release notes, asset SHA-256 and download. GitHub also generates source archives, so every tracked file and reachable commit must be suitable for publication. Leave earlier tags intact.

If a check blocks publication, fix the offending content in all unpublished commits. Removing it only from the latest tree leaves earlier versions accessible. Never bypass a failed check.
