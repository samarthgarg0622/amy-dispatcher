# Releasing AMY

1. Update `VERSION` with the next stable version and add its changes to `CHANGELOG.md`. Use an integer major, minor, and patch number without leading zeros.
2. Test from an isolated Git origin and Codex home. Test fresh installation, migration, a read-only check, exact-release application, rollback, and a source failure. Confirm the release's profile preserves the expected dispatch behavior.
3. Commit the release and create an annotated tag of the form `vMAJOR.MINOR.PATCH` on that commit. Publish the branch and release tag together, then use the changelog entry as the GitHub release description if creating a release page.

```sh
amy_version="$(cat VERSION)"
git tag -a "v$amy_version" -m "AMY $amy_version"
git push --atomic origin main "refs/tags/v$amy_version"
```

Clients discover stable tags numerically. The tagged commit must contain regular files named `AMY.toml`, `amy.py`, and `VERSION`, with the version matching the tag. Keep published tags immutable. Publish a higher version to fix a faulty release. The updater identifies releases by their tag object ID, so moving a tag can break existing installed state and pending offers.

The existing updater must be able to install the next package and hand off to its new updater. For changes that require a new installation format or a newer Python version, ship a compatible transition release or document an explicit reinstall path. Keep account configuration and testing evidence outside the public repository.
