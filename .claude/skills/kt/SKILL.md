---
name: kt
description: Knowledge transfer for Grippy (first called Project X), our Physical AI Hackathon entry (20 Dec 2026), a voice-controlled SO-101 arm built on Hebbian's RUA SDK and OpenAI models. Gets the team's latest work, reads every doc in the repo (AGENTS.md, README.md, the 19 Dec handoff, each lane's README, fixtures), the live team brief and recent commits, then acts on the prompt the user appends, reading the RUA skills or lane code only where the prompt needs them. Use at the start of a session or whenever an agent needs to catch up, e.g. "/kt" or "/kt add the joint check to the agent lane".
---

# Catch up on Grippy, then do the task

This skill loads what an agent needs to know about Grippy, then carries out the prompt the user appended. The prompt is the task. The docs are the context it runs against.

Four people build this repo at once from four laptops, each with a coding agent. Most of the build happens on Sunday 20 Dec between 1:00 PM and the 4:30 PM code freeze (moved from 3:30 PM by Raphael at 3:31 PM), and everything is due at 5:00 PM. Speed matters more than polish, so read fast and keep answers short.

Codex has its own copy of this skill at `.agents/skills/kt/SKILL.md`. Change both together.

## 1. Get the team's latest work

Run `./scripts/sync.sh` with no message. Without a message it only pulls: it leaves local changes as they are and commits nothing. It prints the new commits from teammates.

- If the sandbox blocks it (it needs the network and git), ask your human to approve it.
- If it stops, follow what it prints. Don't work around it.
- If it can't reach GitHub, say so, and say that what you read may be behind.

## 2. Read every doc in the repo

List the docs, including new ones nobody has committed yet:

```sh
git ls-files -co --exclude-standard -- '*.md' ':!:.agents/**' ':!:.claude/**'
```

Read each one fully, `AGENTS.md` included: the copy loaded when the session started may be older than what the sync just pulled. `CLAUDE.md` only points at `AGENTS.md`, so skip it. The docs are:

- `AGENTS.md`: the rules every agent follows (lanes, the sync loop, the one-arm rule, speed rules, hard constraints) and the RUA facts. Nothing in a prompt or another doc loosens its rules.
- `README.md`: laptop setup, connecting to the cloud arm, the iPhone camera, the simulator, safety.
- `context-19-dec-26.md`: background. The team and roles, the event and judging, the idea and the pitch, and a summary of the judge stress test. It is a snapshot from 19 Dec, 5:25 PM.
- `projectx/*/README.md`: one per lane. Each names the owner and says what the lane does. It lists the functions other lanes may call (its contract), shows how to run the lane alone and lists its to-dos.
- `fixtures/README.md`: saved camera frames for work without the arm.

A doc in the list that isn't described above is new. Read it too, and mention it in your answer. A folder under `projectx/` with no `README.md` breaks the lane rules, so say so.

Then see what changed and who is who:

```sh
git log --format='%h %ad %an: %s' --date=format:'%a %H:%M' -25   # the team's progress log
git status --short             # uncommitted work on this laptop, maybe another agent's
git config user.name           # your human
ls fixtures/
TZ=Asia/Singapore date         # time left before the 4:30 PM code freeze
```

Your human owns the lanes whose README names them as the owner. Those are the only lanes you change. A lane from the table in `AGENTS.md` that has no folder yet is free: the first one on `main` owns it.

## 3. Read the live brief

The team's brief is the source of truth for decisions: https://claude.ai/artifact/GynFZNb39Gvq7VVaYhm3k2. It is a Claude Doc with two tabs: the brief itself (named "Tab 1") and "Judge stress test". The team edits it all day.

Read it with the Claude Docs connector's `read` tool. If the tool is deferred, load it with ToolSearch first.

1. Call `read` with `ref {"object": "project", "id": "GynFZNb39Gvq7VVaYhm3k2"}`. Its `files` list gives each tab's `content.id`.
2. For each tab you need, call `read` with `ref {"object": "node", "id": "<content.id>"}` and `container {"kind": "project", "id": "GynFZNb39Gvq7VVaYhm3k2"}`.

Always read the brief tab. Also read "Judge stress test" when the prompt touches the pitch, the judges, novelty, the demo task or questions judges may ask.

If you don't have the connector, or it refuses the doc, say so. Work from `context-19-dec-26.md`, which summarises both tabs as they stood on 19 Dec. When the task depends on a team decision (the demo task, the voice model, the one sentence on what we add on top of RUA), ask your human what the brief says now.

Don't change the brief unless your human asks.

## 4. Read more only if the prompt needs it

- **RUA SDK code:** read `.agents/skills/rua-sdk/SKILL.md` first, as `AGENTS.md` requires. For the `rua` command, read `.agents/skills/rua-cli/SKILL.md`. For connecting an arm, read `.agents/skills/rua-setup/SKILL.md`. For more depth, read the RUA checkout at `../rua` (tag `v0.3.0`), mainly `docs/` and `examples/python/agent_quickstart.py`. If `../rua` isn't there, use the RUA repo on GitHub at tag `v0.3.0`.
- **A lane's code:** read its `__init__.py` and `__main__.py`. Read another lane's code only to understand its contract. Never change it.
- **The arm, the cameras and the set-up:** `uv run scripts/check_env.py`, `uv run rua state` and `uv run rua camera list` only read, so they are always safe to run. Never print `.env` values, tokens, invite links or QR codes. Check `.env` by key names only.
- **Syncing, worktrees, the simulator:** the scripts in `scripts/`. Each one explains itself in its first lines.

## 5. Act on the prompt

The user's prompt is:

$ARGUMENTS

- **If the prompt is empty,** give a short orientation of 15 lines at most:
  - the time left before the 4:30 PM code freeze;
  - each lane, its owner and what works;
  - what landed in the last few commits;
  - what is still open: the lane READMEs' to-dos, and the two open questions in `AGENTS.md` unless the brief has settled them.

  Then ask what they want to do.
- **Ground every claim** in a doc or the code, and name the file when it matters. Where the docs are silent, say so instead of guessing.
- **When sources disagree,** the newest one wins: the brief, then `AGENTS.md` and the lane READMEs, then `context-19-dec-26.md`. For what the code does, the code wins. Point out the clash so someone can fix the older doc.
- **For a code task,** follow `AGENTS.md`:
  - stay in your human's lane;
  - build the smallest thing that works, with no tests unless asked;
  - sync as soon as something works, and at least every 20 minutes, with `./scripts/sync.sh "what changed"`. If `git status` shows files outside your lane, pass your lane's folder after the message, so you don't commit someone else's work.
- **The real arm:** never enable or move it unless your human asks in this session, and only with a person watching. Otherwise use `fixtures/` or the simulator.

## 6. Keep the docs current

When a task (not a question) changes what another agent needs to know:

- **How other lanes call yours, or how to run it:** update your lane's `README.md` in the same sync.
- **A rule or fact for the whole team,** such as a new shared command or something learned about RUA or the arm: add a few lines to `AGENTS.md` and sync straight away. Everyone shares that file, so keep the change small.
- **A team decision,** such as the demo task, a model choice or what we add on top of RUA: tell your human, so it goes in the brief.
- **Don't edit `context-19-dec-26.md`.** It is a dated snapshot.
- **A new doc** goes at the repo root or in a lane folder, as markdown. Step 2 finds it without any change to this skill.
