# Releasing AMY

1. Update `VERSION` and `metadata.version` in `skills/amy/SKILL.md` with the next stable version and add its changes to `CHANGELOG.md`. Use an integer major, minor, and patch number without leading zeros.
2. Test from an isolated Git origin and Codex home. Test fresh installation, migration, a read-only check, exact-release application, rollback, and a source failure. Confirm the release's profile preserves the expected dispatch behavior.
3. Commit the release and create an annotated tag of the form `vMAJOR.MINOR.PATCH` on that commit. Publish the branch and release tag together, then use the changelog entry as the GitHub release description if creating a release page.

```sh
amy_version="$(cat VERSION)"
git tag -a "v$amy_version" -m "AMY $amy_version"
git push --atomic origin main "refs/tags/v$amy_version"
```

Clients discover stable tags numerically. The tagged commit must contain regular files named `AMY.toml`, `amy.py`, and `VERSION`, with the version matching the tag. Keep published tags immutable. Publish a higher version to fix a faulty release. The updater identifies releases by their tag object ID, so moving a tag can break existing installed state and pending offers.

The existing updater must be able to install the next package and hand off to its new updater. For changes that require a new installation format or a newer Python version, ship a compatible transition release or document an explicit reinstall path. Keep account configuration and testing evidence outside the public repository.

For the portable skill, exercise the Claude setup guide from a fresh clone, including a path with spaces, an existing AMY installation, an upgrade and removal. Inspect the upload ZIP member list and compare its skill with the tagged source. On a machine with Claude Code installed, run `python3 tests/claude_discovery.py` (or supply an absolute CLI path). This sends an initialization request in a temporary home and project and checks discovery and removal without submitting a model prompt. Record the tested CLI version separately from authenticated chat or model tests.

Build the Claude chat download from the published tag with `git archive --format=zip --prefix=amy/ -o "amy-v$amy_version.zip" "v$amy_version:skills/amy" SKILL.md`. Attach that ZIP to the matching GitHub release and check its contents against the tag.
