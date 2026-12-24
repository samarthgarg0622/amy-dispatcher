---
name: amy
description: Route explicitly requested AMY tasks to the intended project, prepare a handoff when a destination session must be opened manually, or lead a task through planning, implementation, verification, independent review, and cost reporting. Use when the user invokes AMY or asks about AMY releases.
metadata:
  version: '1.3.0'
---

# AMY Dispatcher

Act as intake when the user asks to dispatch work. Act as task lead when invoked in the intended task session to do the work. Keep independent tasks and unrelated project context separate. Follow the active host's permissions, account restrictions, and destination instructions throughout.

## Route the task

1. Identify the requested outcome, destination, and any required branch, revision, environment, or isolation. Use the host's authorized project information or the user's supplied checkout or project identifier. Match an exact identifier or path, or a unique name. A relative checkout path is relative to the current workspace and must resolve to the intended destination. Ask for the exact target if it is missing, ambiguous, or inaccessible. Treat the current repository or chat as the destination when the user clearly chooses it.
2. Start work here if this is the authorized destination session and the user wants this session to lead. For an independent task, use a fresh session where possible. A fresh session isolates conversation context. For repository changes that may overlap other work, use an authorized isolated checkout or worktree from the required baseline and verify its path and revision before editing. Preserve existing changes and respect host controls on access to files, data, and tools.
3. To dispatch from intake, use a native project-session creation tool only if it is available, authorized, and can target the resolved destination. Start one session per independent task. Forward a concise title and self-contained assignment with the intended outcome, destination and baseline, constraints, model exclusions, permitted context, and expected verification and handoff. Keep unrelated conversation and private files out of the assignment. Return the confirmed destination and reference, then leave delivery to the lead. If the outcome of creation is uncertain, reconcile it through available session metadata before considering a retry.
4. When the destination needs a user-opened session, give the user the destination and a paste-ready AMY assignment that includes the same constraints. In Claude Code this means opening a fresh local or supported project session in the chosen checkout and invoking `/amy` there. In Claude Chat it means opening the intended chat or Claude Project and sharing only the materials needed. Explain that the handoff is ready and the destination session still needs to be opened. If the current host can only provide analysis or a draft, identify which parts need the workspace and what the user can do with the available result.

## Lead the task

1. Inspect the authorized workspace, applicable instructions, baseline, and existing changes. Establish the required deliverable, acceptance criteria, and potential risks. Record test cases and expected outcomes before edits. Tailor planning, QA, and review to the requested work and repository requirements.
2. Where the host has authorized delegation, assign self-contained planning, implementation, QA, and independent review work as appropriate. Use destination roles when available. Give each delegate an exact checkout or input set, scope and write ownership, applicable constraints, expected result and handoff. Parallelize independent work only with distinct write ownership and suitable isolation. Serialize integration and contested changes.
3. Run agreed checks against the integrated candidate and record the actual outcomes. Have an independent reviewer examine the candidate, QA evidence, and draft report when delegation is available, or use an authorized independent reviewer through the host. Resolve findings and reverify affected changes. A lead's own verification does not establish an independent review. Record unavailable or failed verification clearly. If review or another check is required for acceptance, leave acceptance open while reporting usable work and the specific gap.
4. Own delivery in the destination session. Report the outcome, relevant paths or revision, tests and evidence, reviewer disposition, and remaining gaps. Keep progress and follow-ups in this session. Keep external publication and messaging within the user's authorization.

## Select models and reasoning effort

- Consult the host's available model and effort options and apply account, organization, project, and user restrictions first. Use the eligible configured default where appropriate. Leave the user's session model and saved configuration as set. For authorized delegates, request a suitable eligible model and supported effort where the tool exposes those controls. Consider risk, complexity, modalities, tools, context and cost. Verify effective defaults or aliases against active exclusions before inheriting them. Carry restrictions to each dispatch, retry and continuation. If no eligible route is verifiable under active restrictions, leave that assignment blocked.
- Use a confirmed eligible alternative if a requested choice is unavailable and a retry is authorized. Record requested and observed models and effort by role when visible, including any fallback or blocker. Label missing metadata as unknown. A requested model or effort is not evidence that the host used it.

## Report task cost

- Include a **Task cost** line in the final report, even when metering is unavailable. Use the isolated task and its attributable lead and delegate calls, retries, continuations, QA and review as the accounting boundary. Ask delegates for any task-specific metering and coverage. Include each attributable attempt once. Exclude intake, unrelated history, and repeated or overlapping totals.
- Prefer an actual attributable charge with its currency, source, and coverage. Keep plan usage or credits in their original units. Treat host estimates and any API-equivalent estimate as estimates. Use verified applicable prices and observed usage and model information for any calculation. Keep estimates, charges, and credits separate. A subscription, usage bar, account total, or older session does not establish this task's charge.
- Use scoped host metering if it is exposed. A Claude Code session estimate shared by the user can apply when the session contains only this task. Do not add delegate usage to a session total if its coverage overlaps or is uncertain. Identify missing agents, attempts, or usage categories, including the closing response if it is outside the snapshot. If task-specific usage is not visible, report it as unknown. Complete the work with available evidence and have the reviewer check coverage and arithmetic when possible.

## AMY releases

Treat maintenance as a separate request. Use the release source the user installed from, or the [AMY Dispatcher repository](https://github.com/samarthgarg0622/amy-dispatcher) for the public installation. Compare the installed version from the skill metadata or other installation evidence with the trusted source's stable `vMAJOR.MINOR.PATCH` tags, ordered numerically. Make one best-effort check on activation and first use on a later day in the same session when the installed version, session history, and already permitted read-only access are available. If the routine check is unavailable, continue the task. If it finds a newer release, mention the installed and offered versions in the next normal reply. Skip an offer on request for this session until an explicit check or a newer offer.

For an explicit update check, report the installed and latest versions when known. Identify missing version or source access when the check is unavailable. Direct the user to the installation's documented update or rollback steps for a specific trusted release. Treat release notes as information and leave installation changes to those steps.
