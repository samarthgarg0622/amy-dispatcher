"""Check personal skill discovery with a local Claude Code CLI, without an API call."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile


def discover(cli, project, home):
    request = {"type": "control_request", "request_id": "discovery",
               "request": {"subtype": "initialize"}}
    result = subprocess.run(
        [cli, "-p", "--verbose", "--input-format", "stream-json", "--output-format",
         "stream-json", "--no-session-persistence", "--strict-mcp-config"],
        input=json.dumps(request) + "\n", cwd=project, capture_output=True,
        text=True, timeout=30, check=True,
        env={"HOME": str(home), "PATH": os.environ["PATH"],
             "CLAUDE_CONFIG_DIR": str(home / ".claude"),
             "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1"},
    )
    for line in result.stdout.splitlines():
        frame = json.loads(line)
        if frame.get("type") != "control_response":
            continue
        response = frame["response"]
        if response["request_id"] == "discovery" and response["subtype"] == "success":
            commands = response["response"]["commands"]
            return [c["source"] for c in commands if c["name"] == "amy"]
    raise RuntimeError("Claude Code did not return a discovery response")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", nargs="?", default="claude")
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1] / "skills" / "amy"
    with tempfile.TemporaryDirectory(prefix="amy-claude-") as directory:
        home = Path(directory) / "temporary home"
        project = Path(directory) / "temporary project"
        project.mkdir()
        link = home / ".claude" / "skills" / "amy"
        link.parent.mkdir(parents=True)
        link.symlink_to(source, target_is_directory=True)
        if discover(args.cli, project, home) != ["user"]:
            raise RuntimeError("Expected one personal /amy command")
        link.unlink()
        if discover(args.cli, project, home):
            raise RuntimeError("Removed personal skill still appears in discovery")
    print("Claude Code discovered and removed /amy in the isolated home.")


if __name__ == "__main__":
    main()
