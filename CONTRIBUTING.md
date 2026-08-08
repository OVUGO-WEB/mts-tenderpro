# Contributing to MTS TenderPro AI

## Development Setup

```bash
# Backend
cd apps/api
pip install -r requirements.txt
cp .env.example .env
python -m pytest tests/ -q
uvicorn app.main:app --reload --port 8000

# Frontend
cd apps/web
npm install
npm run dev
```

## Code Style

- **Python**: Pydantic v2, type hints, SQLAlchemy 2.0
- **TypeScript**: Strict mode, no `any` unless necessary
- **No comments** unless asked (self-documenting code)
- **DRY**: Reuse existing infrastructure (auth, DB, UI)

## Architecture Principles

1. **Provider abstraction**: Mock → Real via `.env` config
2. **Evidence-driven**: Every AI result traceable to source
3. **Owner-scoped**: Users only access their own data
4. **Business rules**: See AGENTS.md §57 (never violate)

## Testing

```bash
# Run all tests
python -m pytest tests/ -q

# Typecheck frontend
cd apps/web && node node_modules/typescript/bin/tsc --noEmit
```

## Commit Messages

```
<type>: <description> — what + test results

Examples:
  feat: Bid/No-Bid Engine §6 — scoring engine + API + 28 tests
  fix: rate limiting 429 — make permissive for tests
  docs: API reference — add /prices/* endpoints
```

## Pull Requests

1. All tests pass (`python -m pytest tests/ -q`)
2. Typecheck passes (`npx tsc --noEmit`)
3. No new security issues
4. Follows existing patterns
