# AMY Dispatcher

AMY routes a task to its project and gives the destination a workflow for implementation, verification, independent review and cost reporting. Choose the integration for your app.

- **Codex desktop** can open a visible task chat in a named project and return its reference. Follow the Codex instructions below.
- **Claude Code** can load AMY as a personal skill. Start a fresh session in the destination repository and invoke `/amy`.
- **Claude chat** can load an uploaded AMY skill. Work with the project context and tools available in that conversation.

For Claude installation, updates, removal and capability limits, see the [Claude setup guide](CLAUDE-HOSTS.md).

## Install in Codex

Use macOS or Linux with Git, Python 3.11 or newer, and the Codex desktop app with project lookup and chat creation available. Add or join the projects you want to dispatch to before using AMY. Use the same `CODEX_HOME` as the desktop app if you changed it from `~/.codex`.

```sh
git clone https://github.com/samarthgarg0622/amy-dispatcher.git
cd amy-dispatcher
python3 amy.py install
```

The installer uses the clone's `origin` and its latest stable `vMAJOR.MINOR.PATCH` tag. For a local repository or mirror you trust, run `python3 amy.py install --source /path/to/amy-dispatcher`, or pass its HTTPS Git URL. AMY installs its profile at `agents/AMY.toml` and stores its updater and release history in `amy/dispatcher/` under your Codex home. It uses symbolic links to switch the profile and updater together. Keep the clone if you want to browse the source or change the configured update source later.

### Migrate from the ZIP

Run the same installer with the Codex home that holds your existing AMY profile. The installer copies the previous `AMY.toml` into its private rollback directory before switching to the tagged release. It retains your `amy/model-denylist.txt` and other Codex settings. If you customized the profile, keep a separate copy of those edits before migrating. Send the activation message below in your existing AMY chat.

## Activate and dispatch

Open a top-level **Codex** chat outside any project and name it **AMY**. Send this message, including your custom Codex home path if applicable.

> Read `agents/AMY.toml` from my Codex home (`CODEX_HOME` if set, otherwise `~/.codex`). Follow its `developer_instructions` as AMY in this chat. Re-read the installed profile before each dispatch. Confirm that you loaded it and are ready.

Send a request such as “AMY, open a task in the Website project to review the checkout flow and report the findings.” Open the returned task chat to see progress and the reviewed report. The destination project needs subagent support for delegated work.

### Task cost

The reviewed report in the project chat includes a **Task cost** line covering the lead and its delegated work. It gives the attributable charge and currency when available, or measured usage and a separately labeled API-equivalent estimate for the portion with verified prices. Credits stay in credits. The report identifies missing coverage, including the response that delivers the report.

On supported local Codex sessions, the project lead can run the installed updater’s `task-usage` command with the thread IDs returned by its delegates, parents first. It reads local metering for the current task and the supplied descendants. Pass `--native` to also request thread-specific metering from a supported local Codex app server. The report distinguishes provider-reported USD usage, estimated credits, API-equivalent prices and invoiced charges. Tasks can finish with a cost marked unknown if metering is unavailable.

## Updates in Codex

AMY checks during activation and on the first dispatch of a later day in the same chat, if the session can access the updater and source. When it sees a newer stable tag, it tells you which version is available. Read the [changelog](CHANGELOG.md) to see what changed.

- Say **“Check for AMY updates”** to check on demand.
- After AMY shows a release, say **“Update AMY to vX.Y.Z”** to install that offer. AMY applies the exact Git tag object from the check and re-reads the profile.
- Say **“Skip this AMY update”** to dismiss the offer in this chat. You can check again whenever you want.
- Say **“Roll back AMY”** to restore the preceding local installation. After migrating from the ZIP, rolling back from the first managed release restores your original profile.

Network and tool permissions depend on the active Codex session. If the session cannot check the source, AMY can continue dispatching. You can also use these commands in a local terminal.

```sh
amy_updater="${CODEX_HOME:-$HOME/.codex}/amy/dispatcher/current/amy.py"
python3 "$amy_updater" check
python3 "$amy_updater" apply vX.Y.Z RELEASE_ID_FROM_CHECK
python3 "$amy_updater" rollback
```

AMY checks the configured repository because its release profile and updater affect what runs in your Codex session. Use a source you trust. If you edited a managed profile or updater, save your edits and restore the file from the exact installed tag before applying an update. Use a personal fork as the trusted source if you want to maintain your own profile across releases.

## Model access

AMY propagates account and project model restrictions to each destination. For local exclusions, create `amy/model-denylist.txt` under your Codex home and put one exact model ID on each line. Empty lines and comment lines beginning with `#` are ignored. Keep this file local to the account it describes.

## Release and uninstall

For release instructions, see [RELEASING.md](RELEASING.md). To uninstall, remove `agents/AMY.toml` and the `amy/dispatcher/` directory from your Codex home. If you want the previous profile, roll back to it first and keep that restored file. Keep or remove the separate model denylist according to your preference. Existing project task chats stay in their projects.

AMY is available under the [MIT License](LICENSE).
