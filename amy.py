#!/usr/bin/env python3
"""Install and update AMY from stable tags in a trusted Git repository."""

import argparse
import contextlib
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess
import tempfile
import time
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


def native_thread_usage(thread_ids):
    """Read native usage for explicitly attributable threads through Codex."""
    thread_ids = tuple(thread_ids)
    if not thread_ids or any(
        not isinstance(thread_id, str) or not THREAD_ID.fullmatch(thread_id)
        for thread_id in thread_ids
    ):
        return {}

    # The desktop supplies this path. Avoid resolving executables through the project PATH.
    cli = Path(os.environ.get("CODEX_APP_RUNTIME_CLI_PATH", ""))
    if not cli.is_absolute() or cli.name != "codex":
        return {}
    amounts = {}
    directory = Path.home()
    try:
        options = {
            "cwd": directory,
            "stdin": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "timeout": 2,
        }
        version_output = subprocess.check_output([cli, "--version"], **options).decode().strip()
        prefix, _, version_number = version_output.partition(" ")
        if prefix != "codex-cli" or not re.fullmatch(
            r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][\w.+-]+)?", version_number,
        ):
            return {}

        # Older servers may ignore unknown parameters and perform an account-wide request.
        # Require both the exact-thread schema and a matching version on this connection.
        with tempfile.TemporaryDirectory(prefix="amy-usage-schema-") as schema_dir:
            subprocess.run(
                [cli, "app-server", "generate-ts", "--experimental", "--out", schema_dir],
                stdout=subprocess.DEVNULL, check=True, **options,
            )
            schema = Path(schema_dir)
            params = (schema / "v2" / "GetAccountTokenUsageParams.ts").read_text()
            requests = (schema / "ClientRequest.ts").read_text()
            usage_method = (
                r'"method":\s*"account/usage/read",\s*id:\s*RequestId,\s*'
                r'params\??:\s*GetAccountTokenUsageParams\b'
            )
            if not (re.search(r"\bthreadId\??:\s*string\b", params)
                    and re.search(usage_method, requests)):
                return {}

        with subprocess.Popen(
            [cli, "app-server", "--stdio"], cwd=directory, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ) as server:
            try:
                _read_native_usage(server, version_number, dict.fromkeys(thread_ids), amounts)
            finally:
                server.kill()
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError):
        pass
    return amounts


def _read_native_usage(server, version_number, thread_ids, amounts):
    fields = {
        "nativeUsageUsdMicros": "native_usd_micros",
        "estimatedUsageUsdMicros": "estimated_usd_micros",
        "estimatedUsageCreditsMicros": "estimated_credit_micros",
    }
    deadline = time.monotonic() + 4
    buffer = b""
    with selectors.DefaultSelector() as selector:
        selector.register(server.stdout, selectors.EVENT_READ)

        def send(message):
            server.stdin.write(json.dumps(message).encode() + b"\n")
            server.stdin.flush()

        def result(request_id):
            nonlocal buffer
            while time.monotonic() < deadline:
                line, separator, rest = buffer.partition(b"\n")
                if separator:
                    buffer = rest
                    message = json.loads(line)
                    if isinstance(message, dict) and message.get("id") == request_id:
                        payload = message.get("result")
                        return payload if isinstance(payload, dict) else {}
                    continue
                timeout = max(0, deadline - time.monotonic())
                if len(buffer) > 2 ** 20 or not selector.select(timeout):
                    break
                chunk = os.read(server.stdout.fileno(), 65536)
                if not chunk:
                    break
                buffer += chunk
            return {}

        send({
            "id": 0,
            "method": "initialize",
            "params": {
                "clientInfo": {"name": "amy", "title": "AMY", "version": "1"},
                "capabilities": {"experimentalApi": True, "requestAttestation": False},
            },
        })
        agent = result(0).get("userAgent")
        match = re.match(r"[^/]+/([^\s]+)(?:\s|$)", agent) if isinstance(agent, str) else None
        if not match or match[1] != version_number:
            return
        send({"method": "initialized"})

        for request_id, thread_id in enumerate(thread_ids, 1):
            if time.monotonic() >= deadline:
                break
            send({"id": request_id, "method": "account/usage/read", "params": {"threadId": thread_id}})
            usage = result(request_id).get("threadUsage")
            if not isinstance(usage, dict) or usage.get("threadId") != thread_id:
                continue
            meters = {}
            for field, label in fields.items():
                value = usage.get(field)
                meters[label] = value if type(value) is int and 0 <= value < 2 ** 64 else None
            if any(value is not None for value in meters.values()):
                amounts[thread_id] = meters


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


THREAD_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}")
TOKEN_FIELDS = (
    "input_tokens", "cached_input_tokens", "cache_write_input_tokens",
    "output_tokens", "reasoning_output_tokens", "total_tokens",
)


def rollout_records(stream):
    # A rollout may contain large tool results or media. Skip oversized records
    # and flag possible gaps without retaining their contents in memory.
    limit = 8 * 1024 * 1024
    while line := stream.readline(limit + 1):
        if len(line) > limit:
            while line and not line.endswith(b"\n"):
                line = stream.readline(limit + 1)
            yield None
            continue
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            row = None
        yield row if isinstance(row, dict) else None


def thread_rollout(thread_id):
    name = f"rollout-*-{thread_id}.jsonl"
    paths = list((CODEX_HOME / "sessions").glob(f"????/??/??/{name}"))
    paths.extend((CODEX_HOME / "archived_sessions").glob(name))
    if len(paths) == 1 and paths[0].resolve() == paths[0] and paths[0].is_file():
        return paths[0]
    raise ValueError("Unique regular rollout unavailable")


def response_measurement(payload):
    model = payload.get("model")
    if not isinstance(model, str) or not MODEL_ID.fullmatch(model):
        model = None
    usage = payload.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    counts = {}
    for field in TOKEN_FIELDS:
        value = usage.get(field)
        if type(value) is int and 0 <= value < 2 ** 63:
            counts[field] = value
    return model, counts


def consistent_tokens(counts):
    # Cache reads/writes are input breakdowns. Reasoning is included in output.
    for total, part in (("input_tokens", "cached_input_tokens"),
                        ("input_tokens", "cache_write_input_tokens"),
                        ("output_tokens", "reasoning_output_tokens"),
                        ("total_tokens", "input_tokens"), ("total_tokens", "output_tokens")):
        if part in counts and total in counts and counts[part] > counts[total]:
            return False
    if {"input_tokens", "cached_input_tokens", "cache_write_input_tokens"} <= counts.keys():
        if counts["cached_input_tokens"] + counts["cache_write_input_tokens"] > counts["input_tokens"]:
            return False
    if {"total_tokens", "input_tokens", "output_tokens"} <= counts.keys():
        return counts["total_tokens"] == counts["input_tokens"] + counts["output_tokens"]
    return True


def group_responses(responses, threshold):
    groups = {}
    for measurement in responses.values():
        if measurement is None:
            continue
        model, counts = measurement
        if not counts:
            continue
        input_tokens = counts.get("input_tokens")
        band = None
        if threshold is not None:
            band = "unknown" if input_tokens is None else (
                "above" if input_tokens > threshold else "at_or_below")
        key = (model, band, frozenset(counts))
        if key not in groups:
            groups[key] = {
                "model": model, "responses": 0, "max_input_tokens": None,
                "tokens": dict.fromkeys(TOKEN_FIELDS), "missing_fields": {},
            }
            if band:
                groups[key]["input_band"] = band
        group = groups[key]
        group["responses"] += 1
        if input_tokens is not None:
            group["max_input_tokens"] = max(group["max_input_tokens"] or 0, input_tokens)
        for field in TOKEN_FIELDS:
            if field in counts:
                group["tokens"][field] = (group["tokens"][field] or 0) + counts[field]
            else:
                missing = group["missing_fields"]
                missing[field] = missing.get(field, 0) + 1
    return list(groups.values())


def read_thread_responses(result, verified, current):
    thread_id = result["thread_id"]
    issues = result["issues"]
    responses = {}
    cumulative_total = 0
    saw_aggregate = False
    try:
        with thread_rollout(thread_id).open("rb") as stream:
            records = rollout_records(stream)
            first = next(records, None) or {}
            meta = first.get("payload")
            if (first.get("type") != "session_meta" or not isinstance(meta, dict)
                    or meta.get("id") != thread_id):
                issues["unverified_identity"] = 1
                return responses, cumulative_total
            parent = meta.get("parent_thread_id")
            if thread_id != current and (not isinstance(parent, str) or parent not in verified):
                issues["unverified_parent"] = 1
                return responses, cumulative_total
            verified.add(thread_id)
            for row in records:
                if row is None:
                    issues["unreadable_rows"] = issues.get("unreadable_rows", 0) + 1
                    continue
                payload = row.get("payload")
                if (row.get("type") == "event_msg" and isinstance(payload, dict)
                        and payload.get("type") == "token_count" and payload.get("info")):
                    saw_aggregate = True
                if row.get("type") != "token_usage_record":
                    continue
                if not isinstance(payload, dict) or not isinstance(payload.get("thread_id"), str):
                    issues["unattributed_rows"] = issues.get("unattributed_rows", 0) + 1
                    continue
                if payload["thread_id"] != thread_id:
                    continue  # Forked history can contain another thread's rows.
                cumulative_usage = payload.get("thread_token_usage")
                if isinstance(cumulative_usage, dict):
                    total = cumulative_usage.get("total_tokens")
                    if type(total) is int and 0 <= total < 2 ** 63:
                        cumulative_total = max(cumulative_total, total)
                response_id = payload.get("response_id")
                if (not isinstance(response_id, str) or not response_id.strip()
                        or len(response_id) > 256):
                    issues["unidentified_responses"] = issues.get("unidentified_responses", 0) + 1
                    continue
                measurement = response_measurement(payload)
                # Each response is a single observation, including metered retries.
                # Never add cumulative thread/turn counters or the mirrored token_count.
                if response_id not in responses:
                    responses[response_id] = measurement
                elif responses[response_id] != measurement:
                    responses[response_id] = None
                if not consistent_tokens(measurement[1]):
                    responses[response_id] = None
    except (OSError, ValueError, RuntimeError):
        issues["rollout_unavailable"] = 1
    if not responses and saw_aggregate:
        issues["unattributed_aggregate_usage"] = 1
    return responses, cumulative_total


def summarize_responses(result, responses, cumulative_total, ambiguous_ids, threshold):
    issues = result["issues"]
    # Forked history with intact ownership is already filtered. If two owners
    # explicitly claim the same response, neither thread has reliable attribution.
    ambiguous = ambiguous_ids.intersection(responses)
    if ambiguous:
        issues["ambiguous_response_owner"] = len(ambiguous)
        for response_id in ambiguous:
            del responses[response_id]
    rejected = sum(value is None for value in responses.values())
    if rejected:
        issues["inconsistent_responses"] = rejected
    empty = sum(value is not None and not value[1] for value in responses.values())
    if empty:
        issues["responses_without_usage"] = empty
    observed_total = sum(
        measurement[1].get("total_tokens", 0)
        for measurement in responses.values() if measurement is not None
    )
    if cumulative_total > observed_total:
        issues["cumulative_usage_gap"] = 1
    groups = result["groups"] = group_responses(responses, threshold)
    if groups:
        incomplete = any(g["model"] is None or g["missing_fields"] for g in groups)
        result["status"] = "partial" if issues or incomplete else "observed"
    elif not issues:
        issues["no_response_usage"] = 1


def task_usage(children, threshold, native):
    current = os.environ.get("CODEX_THREAD_ID", "")
    result = {"source": "Codex local token_usage_record", "input_threshold": threshold,
              "threads": []}
    if not THREAD_ID.fullmatch(current):
        return {**result, "status": "unavailable", "reason": "Current Codex thread ID unavailable"}
    verified = {current}
    threads = result["threads"]
    observations = []
    seen_ids = set()
    ambiguous_ids = set()
    for thread_id in dict.fromkeys([current, *children]):
        if not THREAD_ID.fullmatch(thread_id):
            threads.append({"thread_id": None, "status": "unavailable", "groups": [],
                            "issues": {"invalid_thread_id": 1}})
            continue
        thread = {"thread_id": thread_id, "status": "unavailable", "groups": [], "issues": {}}
        threads.append(thread)
        responses, cumulative_total = read_thread_responses(thread, verified, current)
        ambiguous_ids.update(seen_ids.intersection(responses))
        seen_ids.update(responses)
        observations.append((thread, responses, cumulative_total))
    for thread, responses, cumulative_total in observations:
        summarize_responses(thread, responses, cumulative_total, ambiguous_ids, threshold)
    if native:
        native_data = native_thread_usage(verified)
        for thread in threads:
            thread["token_status"] = thread["status"]
            native_usage = native_data.get(thread["thread_id"])
            thread["native"] = native_usage
            thread["native_source"] = (
                "Codex app-server account/usage/read" if native_usage is not None else None
            )
            if native_usage is not None and thread["status"] == "unavailable":
                thread["status"] = "partial"
    statuses = {thread["status"] for thread in threads}
    result["status"] = statuses.pop() if len(statuses) == 1 else "partial"
    result["sampled_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return result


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
    usage = commands.add_parser("task-usage", help="sample this task's attributable local usage")
    usage.add_argument("children", metavar="CHILD_THREAD_ID", nargs="*",
                       help="explicit task subagent UUIDs, with parents before their children")
    usage.add_argument("--input-threshold", type=int, metavar="TOKENS",
                       help="group each model's responses above or at/below this input count")
    usage.add_argument("--native", action="store_true", help="also request exact-thread native usage data")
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
        elif args.command == "task-usage":
            if args.input_threshold is not None and args.input_threshold < 0:
                usage.error("--input-threshold must be nonnegative")
            result = task_usage(args.children, args.input_threshold, args.native)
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
