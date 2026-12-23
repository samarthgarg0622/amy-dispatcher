#!/usr/bin/env python3
"""Install and update AMY from stable tags in a trusted Git repository."""

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import tomllib
import uuid


TAG = re.compile(r"v(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
OID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
IDENTIFIER = re.compile(r"[0-9a-f]{32}")
PAYLOAD = ("AMY.toml", "amy.py", "VERSION")
CODEX_HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
ROOT = CODEX_HOME / "amy" / "dispatcher"
PROFILE = CODEX_HOME / "agents" / "AMY.toml"


class UpdateError(Exception):
    pass


class SourceUnavailable(UpdateError):
    pass


def version(tag):
    match = TAG.fullmatch(tag)
    if not match:
        raise UpdateError("Expected a stable release tag such as v1.2.0.")
    return tuple(map(int, match.groups()))


def git(directory, *args, network=False):
    env = {
        key: value for key, value in os.environ.items()
        if key not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                       "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                       "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG_COUNT"}
    }
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        return subprocess.run(
            ["git", "-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
             "-c", "protocol.file.allow=always", "-c", "credential.interactive=never", *args],
            cwd=directory, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12, check=True,
        ).stdout
    except (subprocess.SubprocessError, OSError) as error:
        if network:
            raise SourceUnavailable("Could not reach the configured AMY source. Try again from a network-enabled session.") from error
        raise UpdateError("Git could not read the AMY release.") from error


def source_url(raw, directory):
    if any(ord(char) < 32 for char in raw):
        raise UpdateError("Use an HTTPS Git URL or a local repository path as the AMY source.")
    if raw.startswith("https://") or raw.startswith("file://"):
        return raw
    if not raw or "://" in raw or ":" in raw:
        raise UpdateError("Use an HTTPS Git URL or a local repository path as the AMY source.")
    return str((directory / raw).resolve())


def latest(source):
    with tempfile.TemporaryDirectory(prefix="amy-check-") as directory:
        lines = git(directory, "ls-remote", "--tags", "--refs",
                    "--", source, network=True).decode(errors="replace")
    releases = []
    for line in lines.splitlines():
        oid, _, ref = line.partition("\t")
        tag = ref.removeprefix("refs/tags/")
        if ref.startswith("refs/tags/") and TAG.fullmatch(tag) and OID.fullmatch(oid):
            releases.append((tag, oid))
    if not releases:
        raise SourceUnavailable("The configured AMY source has no stable release tags.")
    return max(releases, key=lambda release: version(release[0]))


def fetch_release(source, tag, oid):
    version(tag)
    if not OID.fullmatch(oid):
        raise UpdateError("Run check to get the exact release ID before applying an update.")
    with tempfile.TemporaryDirectory(prefix="amy-release-") as directory:
        object_format = ["--object-format=sha256"] if len(oid) == 64 else []
        git(directory, "init", "--bare", "--template=", *object_format, "-q")
        ref = f"refs/tags/{tag}"
        git(directory, "fetch", "--no-tags", "--depth=1", "--", source, f"{ref}:{ref}", network=True)
        actual = git(directory, "rev-parse", "--verify", ref).decode().strip()
        if actual != oid:
            raise UpdateError("This release tag changed. Run check again and review the new release ID.")
        commit = git(directory, "rev-parse", "--verify", f"{ref}^{{commit}}").decode().strip()
        files = {}
        for name in PAYLOAD:
            item = git(directory, "ls-tree", commit, "--", name).decode()
            header, _, path = item.rstrip("\n").partition("\t")
            if not header.startswith("100644 blob ") and not header.startswith("100755 blob "):
                raise UpdateError(f"The release is missing a regular {name} file.")
            if path != name:
                raise UpdateError(f"The release has an invalid {name} entry.")
            blob = f"{commit}:{name}"
            size = int(git(directory, "cat-file", "-s", blob))
            if not 0 < size <= 256 * 1024:
                raise UpdateError(f"The release has an invalid {name} size.")
            files[name] = git(directory, "cat-file", "blob", blob)
        if files["VERSION"] != (tag[1:] + "\n").encode():
            raise UpdateError("The release tag and VERSION file disagree.")
        try:
            profile = tomllib.loads(files["AMY.toml"].decode())
            compile(files["amy.py"], "amy.py", "exec")
        except (UnicodeError, ValueError, SyntaxError) as error:
            raise UpdateError("The release has an invalid AMY profile or updater.") from error
        if profile.get("name") != "AMY" or not all(
            isinstance(profile.get(key), str) and profile[key].strip()
            for key in ("description", "developer_instructions")
        ):
            raise UpdateError("The release does not contain a complete AMY agent profile.")
        return files


def digest(data):
    return hashlib.sha256(data).hexdigest()


def private_write(path, data):
    with path.open("xb") as file:
        path.chmod(0o600)
        file.write(data)


def identifier(label):
    if not isinstance(label, str) or not IDENTIFIER.fullmatch(label):
        raise UpdateError("AMY's local update history is invalid.")
    return label


def verify_generation(label):
    directory = ROOT / "releases" / identifier(label)
    state = json.loads((directory / "state.json").read_bytes())
    for name in PAYLOAD:
        path = directory / name
        if path.is_symlink() or digest(path.read_bytes()) != state["files"][name]:
            raise UpdateError(f"Installed {name} has local changes. Save your edits and restore the managed file before updating.")
    return state


def profile_link():
    return os.path.relpath(ROOT / "current" / "AMY.toml", PROFILE.parent.resolve())


def active():
    try:
        target = os.readlink(PROFILE)
    except OSError:
        if not PROFILE.is_symlink():
            return None, None
        raise
    if target != profile_link():
        raise UpdateError("The AMY profile points elsewhere. Save it separately before installing.")
    selection = Path(os.readlink(ROOT / "current"))
    if selection.parts != ("releases", selection.name):
        raise UpdateError("AMY's active release path is invalid.")
    return selection.name, verify_generation(selection.name)


@contextlib.contextmanager
def installation_lock():
    ROOT.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (ROOT / "lock").open("ab") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise UpdateError("Another AMY installation command is running. Try again shortly.") from error
        yield


def switch(path, target):
    staged = path.with_name(f".amy-{uuid.uuid4().hex}")
    try:
        staged.symlink_to(target)
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def create_generation(source, tag, oid, files, previous):
    label = uuid.uuid4().hex
    directory = ROOT / "releases" / label
    directory.mkdir(parents=True, mode=0o700)
    for name, data in files.items():
        private_write(directory / name, data)
    state = {
        "version": tag, "oid": oid, "source": source, "previous": previous,
        "files": {name: digest(data) for name, data in files.items()},
    }
    private_write(directory / "state.json", json.dumps(state).encode())
    return label


def install(explicit_source):
    checkout = Path(__file__).resolve().parent
    if explicit_source is not None:
        source = source_url(explicit_source, Path.cwd())
    else:
        try:
            origin = git(checkout, "remote", "get-url", "origin").decode().rstrip("\n")
        except UpdateError as error:
            raise UpdateError("Clone the AMY repository or supply a trusted repository with install --source.") from error
        source = source_url(origin, checkout)

    tag, oid = latest(source)
    with installation_lock():
        label, state = active()
        if state and version(tag) < version(state["version"]):
            raise UpdateError("This source is older than the installed AMY release.")
        if state and tag == state["version"]:
            if oid != state["oid"]:
                raise UpdateError("This source has a different object for the installed release tag.")
            if source == state["source"]:
                return {"status": "current", "version": tag}

        files = fetch_release(source, tag, oid)
        previous = None
        if state:
            previous = state["previous"] if tag == state["version"] else {"release": label}
        elif PROFILE.exists():
            if not stat.S_ISREG(PROFILE.stat().st_mode):
                raise UpdateError("AMY.toml is not a regular file. Move it somewhere safe before installing.")
            backups = ROOT / "backups"
            backups.mkdir(mode=0o700, exist_ok=True)
            backup = uuid.uuid4().hex
            private_write(backups / backup, PROFILE.read_bytes())
            previous = {"legacy": backup}

        new_label = create_generation(source, tag, oid, files, previous)
        PROFILE.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        switch(ROOT / "current", f"releases/{new_label}")
        if state is None:
            switch(PROFILE, profile_link())
        return {"status": "installed", "version": tag}


def managed():
    label, state = active()
    if state is None:
        raise UpdateError("AMY is not managed by this updater. Run install from the trusted repository first.")
    return label, state


def check():
    _, state = managed()
    tag, oid = latest(state["source"])
    current = state["version"]
    if tag == current and oid != state["oid"]:
        raise UpdateError("The configured source changed the installed release tag.")
    if version(tag) < version(current):
        raise SourceUnavailable("The configured source reports an older release than the installed version.")
    if version(tag) > version(current):
        return {"status": "available", "version": current, "available": tag, "oid": oid}
    return {"status": "current", "version": current}


def apply(tag, oid):
    with installation_lock():
        label, state = managed()
        if version(tag) <= version(state["version"]):
            raise UpdateError("Select a newer release. Use rollback to restore the preceding installation.")
        files = fetch_release(state["source"], tag, oid)
        new_label = create_generation(state["source"], tag, oid, files, {"release": label})
        switch(ROOT / "current", f"releases/{new_label}")
        return {"status": "updated", "version": tag}


def rollback():
    with installation_lock():
        _, state = managed()
        previous = state["previous"]
        if previous is None:
            raise UpdateError("There is no preceding AMY installation to restore.")
        if "release" in previous:
            label = identifier(previous["release"])
            restored = verify_generation(label)
            switch(ROOT / "current", f"releases/{label}")
            return {"status": "rolled_back", "version": restored["version"]}
        backup = ROOT / "backups" / identifier(previous["legacy"])
        staged = PROFILE.with_name(f".amy-{uuid.uuid4().hex}")
        try:
            private_write(staged, backup.read_bytes())
            os.replace(staged, PROFILE)
        finally:
            staged.unlink(missing_ok=True)
        return {"status": "legacy_restored"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="compare installed AMY with the latest stable source tag")
    commands.add_parser("status", help="report the locally installed version")
    initialize = commands.add_parser("install", help="install a stable release and configure its source")
    initialize.add_argument("--source", help="trusted HTTPS Git URL or local repository path")
    update = commands.add_parser("apply", help="apply the exact newer release shown by check")
    update.add_argument("tag")
    update.add_argument("oid")
    commands.add_parser("rollback", help="restore the preceding local installation")
    args = parser.parse_args()
    try:
        if args.command == "install":
            result = install(args.source)
        elif args.command == "check":
            result = check()
        elif args.command == "apply":
            result = apply(args.tag, args.oid)
        elif args.command == "rollback":
            result = rollback()
        else:
            _, state = managed()
            result = {"status": "installed", "version": state["version"]}
    except SourceUnavailable as error:
        print(json.dumps({"status": "unavailable", "message": str(error)}))
        return 1
    except UpdateError as error:
        print(json.dumps({"status": "error", "message": str(error)}))
        return 1
    except (OSError, ValueError, KeyError, TypeError):
        print(json.dumps({"status": "error", "message": "Could not read or write AMY's managed files. Check the Codex home and try again."}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
