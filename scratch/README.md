# scratch/ — how you worked

This folder is where you show how you directed the work. We read it before the interview and walk
through it with you, so it needs to be something we can drill into: from a commit, to the decision
behind it, to the moment in the session where it happened.

Every file here is required, and every one is a starting point for interview questions: expect to
be asked to explain, defend and extend what you wrote.

Keep it honest and keep it raw. Notes written as you go are worth more than a polished write-up
produced at the end. Bullet points are fine.

## What goes where

| Path | What we expect |
|---|---|
| `README.md` (this file) | The timeline table below, filled in as you go. One page. |
| `sessions/` | Raw exports of your coding-agent sessions (any tool, any format). Run `uv run python scripts/redact.py scratch/sessions/` before committing. |
| `architecture.md` | What you built: a diagram, where each control is enforced, one request traced end to end, the designs you turned down. |
| `decisions.md` | Choices you made, the alternatives, and why. Include assumptions you had to make. |
| `risks.md` | What is wrong, weak or untested in your submission, and what you would do about it. |
| `interventions.md` | Times you corrected, rejected or redirected the agent, and why. |
| `hazards.md` | Planted hazards you found (see TASK.md) and what you did about each. |
| `harness/` | How you set your agent up: instruction files, permissions, hooks, custom commands, prompts you reused. |

Worked without a coding agent? Leave `sessions/` and `interventions.md` empty and say so here; the
other files still apply. That is a legitimate way to do this task.

## Linking commits to sessions

Add a trailer to commits so we can jump from a change to the conversation that produced it:

```
Add card sub-agent over MCP tools

Scratch: sessions/02-card-agent.md (turns 14-31)
```

## Timeline

Start the clock when you first open the repo. Rough times are fine.

| Time (min) | What I was doing | What I asked the agent for | What I checked or changed myself | Commit | Session ref |
|---|---|---|---|---|---|
| 0 | | | | | |

## Summary (fill in last, five lines at most)

- Tool(s) and model(s) used:
- Rough split of time: reading / planning / directing the agent / reviewing / hand-coding:
- Approximate model spend, and how you kept it under control:
- What I would do next with another three hours:
- What I cut and why:
