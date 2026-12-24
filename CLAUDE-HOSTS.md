# AMY in Claude

AMY ships a portable [Agent Skill](https://agentskills.io/specification) in `skills/amy/SKILL.md`. Your Claude host supplies access to files, sessions, subagents, models, and usage information. The Codex desktop dispatcher has its own installation described in the [README](README.md).

| Host | Installation | Task workflow |
| --- | --- | --- |
| Claude Code CLI and Claude Desktop **Code** tab in a local session | Personal Claude Code skill | In the intended checkout, a dedicated Claude Code session leads the task. AMY prepares a paste-ready handoff if you ask for another project. Available tools and permissions govern worktrees, subagents, and verification. |
| Claude.ai and Claude Desktop **Chat** tab | Upload an account skill ZIP | Start the intended chat or Claude Project yourself. AMY can lead work with the files and tools available there, or prepare a handoff for repository work in Claude Code. |
| Other Agent Skills hosts | Use the host's documented loader with the `amy` skill directory | The portable workflow uses tools the host actually exposes. Other hosts have no AMY-specific integration or validation as part of this release. |

## Claude Code on your machine

Use a current [Claude Code](https://code.claude.com/docs/en/setup) installation. The [Claude Code changelog](https://code.claude.com/docs/en/changelog) first lists skills in v2.0.20 and worktree support in v2.1.49. Individual tools and controls depend on version, session type, and account policy. Check `claude --version` for the CLI or `/status` in a local Desktop Code session. Desktop bundles its own Claude Code version. [Claude Code desktop reference](https://code.claude.com/docs/en/desktop#claude-code-version-in-the-code-tab)

### Install

The commands below use Git and a POSIX shell on macOS or Linux. They keep a single release checkout under your home directory and link the skill into the documented Claude Code personal skills directory. If your Claude Code session uses a different `CLAUDE_CONFIG_DIR`, set that same path in the shell before installing. [Claude Code skills](https://code.claude.com/docs/en/skills#choose-where-skills-load) · [Claude Code settings](https://code.claude.com/docs/en/settings)

```sh
amy_checkout="$HOME/.amy-dispatcher-claude"
amy_skill="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/amy"
if [ -e "$amy_skill" ] || [ -L "$amy_skill" ] ||
   [ -e "$amy_checkout" ] || [ -L "$amy_checkout" ]; then
  printf '%s\n' 'An AMY skill or checkout already exists. Inspect it before proceeding.' >&2
else
  git clone --no-checkout https://github.com/samarthgarg0622/amy-dispatcher.git "$amy_checkout" &&
    git -C "$amy_checkout" switch --detach refs/tags/v1.3.0 &&
    test -f "$amy_checkout/skills/amy/SKILL.md" &&
    mkdir -p "$(dirname "$amy_skill")" &&
    ln -sn "$amy_checkout/skills/amy" "$amy_skill"
fi
```

### Run a task

For the CLI, open a fresh session in the intended checkout.

```sh
cd "/absolute/path/to/your/checkout" && claude
```

For the Desktop **Code** tab, start a new local session using that checkout as the folder. In either surface, type `/amy` followed by your task. For example:

> `/amy Lead a read-only review of the checkout flow in this repository. Report the findings and verification evidence here.`

If you start in an intake session, ask AMY to prepare an assignment for the exact destination. Open the destination session and paste that assignment after `/amy`. Use a separate session for each independent task. If writes could overlap, start from a different worktree with the intended baseline. The CLI `--worktree` option is available on supported versions. Check which base it chose before editing, or open a worktree you created at your chosen revision. [Claude Code worktrees](https://code.claude.com/docs/en/common-workflows#run-parallel-sessions-with-worktrees)

This release's Claude Code handoff targets a user-opened local session. Shell-side background dispatch with `claude --bg` or `claude agents`, and cloud routing, are separate Claude Code features that have their own setup and permissions. [Claude Code agent view](https://code.claude.com/docs/en/agent-view#dispatch-an-agent-from-your-shell) · [Claude Code cloud sessions](https://code.claude.com/docs/en/desktop#cloud-sessions)

Claude Code can use permitted subagents when the active session exposes them. Per-invocation subagent effort requires v2.1.292 or later, a non-fork subagent, and a supported model. Account and managed settings can govern the effective choice. For cost evidence you can share the **Session** portion of `/usage` from a dedicated CLI task session where your version exposes it. Its dollar figure is an estimate. The report identifies unknown coverage and excludes plan-wide figures. [Claude Code subagents](https://code.claude.com/docs/en/sub-agents#choose-an-effort-level) · [Claude Code usage and costs](https://code.claude.com/docs/en/costs#using-the-usage-command)

### Update or roll back

Review the [changelog](CHANGELOG.md) and [release list](https://github.com/samarthgarg0622/amy-dispatcher/releases). In your shell, select the exact release tag you intend to use. Only fetch from the trusted repository you installed from. A fetch without a force flag rejects an attempt to replace an existing tag.

```sh
amy_checkout="$HOME/.amy-dispatcher-claude"
amy_tag=v1.3.0  # Change this to the exact version you chose.
git -C "$amy_checkout" remote get-url origin
```

After confirming the source, fetch and inspect the release by commit ID.

```sh
amy_release_id=
git -C "$amy_checkout" fetch --no-tags origin "refs/tags/$amy_tag:refs/tags/$amy_tag" &&
  amy_candidate_id=$(git -C "$amy_checkout" rev-parse --verify "refs/tags/$amy_tag^{commit}") &&
  git -C "$amy_checkout" show "$amy_candidate_id:VERSION" "$amy_candidate_id:skills/amy/SKILL.md" &&
  amy_release_id=$amy_candidate_id
```

After reviewing that exact release, switch the dedicated checkout in the same shell. An update stops if the checkout contains local changes. Save custom edits separately before switching.

```sh
amy_changes=$(git -C "$amy_checkout" status --porcelain --untracked-files=all) &&
  [ -z "$amy_changes" ] &&
  [ -n "${amy_release_id:-}" ] &&
  git -C "$amy_checkout" switch --no-overwrite-ignore --detach "$amy_release_id"
```

Start a fresh Claude Code session and invoke `/amy`. To roll back, repeat the steps with an earlier trusted release that ships the Claude skill. The first such release is v1.3.0.

### Remove

Remove the link only if it still points at the checkout installed above. Keep the checkout if you want a local copy of the release.

```sh
amy_skill="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/amy"
if [ -L "$amy_skill" ] &&
   [ "$(readlink "$amy_skill")" = "$HOME/.amy-dispatcher-claude/skills/amy" ]; then
  rm "$amy_skill"
fi
```

Start a fresh session. If `/amy` still appears, check for a project, organization, or account-synced copy. Terminal account skill sync requires Claude Code v2.1.273 or later and sign-in with the same Claude account. Manage an uploaded or synced copy in Claude rather than editing its local cache. [Claude Code skill sync](https://code.claude.com/docs/en/skills#skills-synced-from-claude-ai)

## Claude.ai and Claude Desktop Chat

1. Download the [AMY v1.3.0 skill ZIP](https://github.com/samarthgarg0622/amy-dispatcher/releases/download/v1.3.0/amy-v1.3.0.zip) or build it from the exact tag as shown below.
2. Make sure **Code execution and file creation** (also labeled **Create and edit files**) is enabled. Team and Enterprise accounts can require organization approval for user-created skills.
3. In **Plugins**, choose **Add** → **Upload plugin** and select the skill ZIP. In the earlier layout, use **Customize** → **Skills** → **Create skill** → **Upload a skill**. Enable the uploaded skill if needed. [Claude Help Center instructions](https://support.claude.com/en/articles/12512180-use-skills-in-claude)
4. Open the intended chat or Claude Project. Say “Use my AMY skill to lead this task” and describe the outcome and authorized materials, or ask for a handoff to a Claude Code checkout. Host tools determine what Claude can reach and verify from the chat.

For an update or rollback, download or build the ZIP for the exact release. Save any custom changes, disable the old AMY copy, then upload and enable the selected release. If Claude rejects a duplicate name, remove the old, disabled personal copy before uploading. To stop using AMY, disable it in your skills list. To remove a personal copy, delete it using its menu. An organization-provisioned copy is managed by the organization. [Skill management](https://support.claude.com/en/articles/12512180-use-skills-in-claude)

### Build the ZIP from Git

Run this in a checkout of the trusted repository with the selected release tag already fetched. The archive contains `amy/SKILL.md` inside its own top-level folder. It uses the committed skill from the exact release. [Claude custom skill packaging](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills)

```sh
amy_tag=v1.3.0
amy_release_id=$(git rev-parse --verify "refs/tags/$amy_tag^{commit}") &&
  amy_zipdir=$(mktemp -d) &&
  git archive --format=zip --prefix=amy/ -o "$amy_zipdir/amy-$amy_tag.zip" \
    "$amy_release_id:skills/amy" SKILL.md &&
  printf '%s\n' "$amy_zipdir/amy-$amy_tag.zip"
```
