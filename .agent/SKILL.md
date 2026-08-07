# MTS TenderPro AI — Agent Skill — Continuity & Handoff

> **This skill ensures every AI session continues where the last ended. Install this skill in your agent's skill directory, or keep it at `.agent/SKILL.md` and reference it at session start.**

## Skill Metadata

```yaml
name: mts-tenderpro-continuity
version: 1.0.0
description: Ensures AI sessions for MTS TenderPro AI continue from where the previous ended, with no re-audit, no duplication, and enterprise-grade handoff.
author: MTS TenderPro
triggers:
  - "mts-tenderpro"
  - "tenderpro"
  - "continue where left off"
  - "handoff"
  - "session continue"
```

## Purpose

This skill is a **persistent memory and handoff protocol** for the MTS TenderPro AI project. It solves the problem where:
- Sessions end due to token limits or timeouts
- A new AI starts and doesn't know what was built, what remains, or where to start
- Work is duplicated or architecture is overwritten
- Progress is lost

**With this skill, every AI:**
1. Knows where to start (reads `HANDOFF.md` + `PROGRESS.json`)
2. Knows where to end (Definition of Done §62)
3. Knows what remains (NEXT STEPS in `HANDOFF.md`)
4. Updates handoff before ending so the *next* AI can continue

## Installation

**For Claude Code:**
```bash
# Copy to Claude skills directory
mkdir -p ~/.claude/skills/mts-tenderpro-continuity
cp .agent/SKILL.md ~/.claude/skills/mts-tenderpro-continuity/SKILL.md
```

**For Cursor / Cline / VS Code:**
```bash
# Already at .agent/SKILL.md — reference it in your prompt:
# "Follow the skill at .agent/SKILL.md"
```

**For any AI:**
- At session start, read `AGENTS.md` (which references this skill)
- At session start, read `HANDOFF.md` and `PROGRESS.json`
- At session end, update `HANDOFF.md` and `PROGRESS.json` and commit

## Skill Instructions — What the AI Must Do

### At Session Start (2 minutes)

```bash
# 1. Load skill and handoff
cat .agent/SKILL.md
cat AGENTS.md | head -n 80
cat HANDOFF.md
cat PROGRESS.json | head -n 60
git log --oneline -5
ls docs/

# 2. Verify health
curl -s http://localhost:8000/health
cd apps/api && python -m pytest tests/ -q
cd apps/web && npm run typecheck
```

**You are now oriented. Do NOT re-audit. Go to `HANDOFF.md > NEXT STEPS` and start with the first unchecked item.**

### During Session

- Work incrementally: `INSPECT → PLAN → IMPLEMENT → MIGRATE → TEST → TYPECHECK → LINT → RUN → VERIFY → DOCUMENT → NEXT` (§60)
- Make small coherent changes, test after each, fix errors immediately
- Never create fake features — provider interface + `DEVELOPMENT PROVIDER` mock
- Reuse existing infrastructure — don't duplicate auth/DB/API clients
- Validate server-side — never trust browser/LLM for math/permissions/workflow
- Update `HANDOFF.md` after each major task (every 30 min) and commit

### At Session End (2 minutes — Non-Negotiable)

```bash
# 1. Update handoff with what you just did
vim HANDOFF.md  # Update: LAST SESSION, COMPLETED, NEXT STEPS, BLOCKERS
vim PROGRESS.json  # Update: completed phases, current focus, next step

# 2. Verify
curl -s http://localhost:8000/health
cd apps/api && python -m pytest tests/ -q  # 66 passed?
cd apps/web && npm run typecheck  # PASS?

# 3. Commit
git add .
git status --short
git commit -m "Your message — what you built, tests, health"
git log --oneline -5

# 4. Push if remote exists
git push -u origin main

# 5. Leave clear handoff
cat HANDOFF.md | head -n 30
```

**Next AI will read `HANDOFF.md` and continue — no need to re-explain.**

## Skill Files

This skill relies on 3 files that must always be kept in sync:

| File | Purpose | Who Updates |
|------|---------|-------------|
| `AGENTS.md` | Permanent instructions — where to start, where to end, architecture, rules | Rarely — when architecture changes |
| `HANDOFF.md` | Live state — last session, current focus, next steps, blockers | **Every session** — both start (read) and end (write) |
| `PROGRESS.json` | Machine-readable progress — phases, build, next steps | **Every session** — both start (read) and end (write) |

**Never delete these files. Never let them go stale.**

## Handoff Protocol — The Contract

**Every AI that uses this skill agrees:**

1. **I will read `HANDOFF.md` before writing any code.**
2. **I will continue from `NEXT STEPS`, not re-audit or re-plan from scratch.**
3. **I will update `HANDOFF.md` and `PROGRESS.json` before ending my session.**
4. **I will commit my work so the next AI can see it in `git log`.**
5. **I will leave the app in a runnable state (health ok, tests pass, typecheck pass).**

**If an AI breaks this contract, the next AI will be lost. Don't be that AI.**

## Example — How a Session Flows

**Session N (you are here):**
- Read `HANDOFF.md` → `NEXT STEPS: Bid/No-Bid Engine §6 is next`
- Inspect `apps/api/app/services/` (no bid_decision.py yet)
- Plan: Create `bid_decision.py` + router + tests + UI
- Implement: Write `bid_decision.py` → test → commit
- Update `HANDOFF.md`: Move `Bid/No-Bid Engine` from `NEXT STEPS` to `LAST SESSION > Completed`, update `NEXT STEPS` to next item (`Company Matching §27`)
- Update `PROGRESS.json`: Add `Bid/No-Bid Engine` to `completed_phases`, update `current_focus` to `Company Matching`
- Commit: `git commit -m "Bid/No-Bid Engine §6 — scoring with reasoning, 5 tests"`
- Push: `git push`

**Session N+1 (next AI):**
- Reads `HANDOFF.md` → sees `NEXT STEPS: Company Matching §27 is next`
- Continues from there — no re-audit, no duplication

## Troubleshooting

**"I don't know where to start"**
→ `cat AGENTS.md | head -n 80` + `cat HANDOFF.md` + `cat PROGRESS.json`

**"Tests are failing"**
→ `cd apps/api && python -m pytest tests/ -v` → fix errors immediately, never ignore

**"App not running"**
→ `curl -s http://localhost:8000/health` → if down, `cd apps/api && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload` and `cd apps/web && npm run dev`

**"I don't know what remains"**
→ `cat HANDOFF.md | grep -A 30 "NEXT STEPS"` → first unchecked item is next

**"Session about to end (token limit)"**
→ Commit now: `git add . && git commit -m "WIP: what I just did"` and update `HANDOFF.md` even if incomplete — next AI will continue

## Version History

- `1.0.0` (2026-08-07) — Initial skill for MTS TenderPro AI — covers Phases 0-8, Premium UI, Logistics, and Enterprise Hardening. Ensures continuity across all future sessions until 100% enterprise grade.

---

*This skill is the memory of the project. Keep it alive. Every session starts and ends here.*
