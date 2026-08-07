# Copilot Instructions — MTS TenderPro AI

> **For GitHub Copilot, Cursor, and VS Code AI — Read this first, every session.**

You are working on **MTS TenderPro AI — Personal Edition**, a Namibia-Only private tender intelligence and bid management platform (NAD, Africa/Windhoek).

**Before writing any code, read these 3 files (in order):**

1. `AGENTS.md` — Full instructions: what it is, where to start, where to end, architecture, business rules
2. `HANDOFF.md` — Live handoff: last session, current focus, **NEXT STEPS (your TODO)**, blockers
3. `PROGRESS.json` — Machine-readable progress, build status, next steps

**Then run:**
```bash
git log --oneline -5
curl -s http://localhost:8000/health
cd apps/api && python -m pytest tests/ -q
cd apps/web && npm run typecheck
```

**You are now oriented. Continue from `HANDOFF.md > NEXT STEPS` — first unchecked item is your next task.**

**Key Rules:**
- Don't re-audit — audit is in `docs/ENTERPRISE_AUDIT_2026-08-07.md` and `AGENTS.md`
- Work incrementally: `INSPECT → PLAN → IMPLEMENT → TEST → COMMIT` (small coherent changes)
- Never fake features — provider interface + `DEVELOPMENT PROVIDER` mock
- Reuse existing infrastructure (auth/DB/API clients)
- Validate server-side — never trust browser/LLM for math/permissions
- **Before ending session, update `HANDOFF.md` + `PROGRESS.json` + `git commit` + `git push`**

**Project Structure:**
- `apps/api` — FastAPI + SQLAlchemy + Pydantic (Python 3.13), 19 routers, `apps/api/app/main.py` is entry
- `apps/web` — React 18 + TS + Vite + Tailwind, `apps/web/src/App.tsx` routes, `apps/web/src/components/Layout.tsx` is shell
- `docs/` — Master specs (source of truth) — never delete
- `HANDOFF.md` + `PROGRESS.json` + `.agent/SKILL.md` — handoff system (keep updated)

**Definition of Done (§62):** Backend + DB + Validation + Security + Audit + Tests + UI + Mobile/Offline + AI validated + States (loading/empty/error/offline) + Persist + Integrate

**When done, the app must feel:** *"This is a serious professional procurement intelligence system"* — DISCOVER → UNDERSTAND → QUALIFY → PRICE → SOURCE → COMPLY → REVIEW → SUBMIT → TRACK → LEARN

**Next steps are in `HANDOFF.md` — start there.**
