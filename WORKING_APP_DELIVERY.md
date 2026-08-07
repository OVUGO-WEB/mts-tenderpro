# MTS TenderPro AI — Working App Delivery
**Status:** Building Real App — Not a Prototype
**You will pull this in VS Code and have a usable system.**

This is the **actual codebase** at `/home/user` — not examples.

### How to Pull in VS Code

**Option 1 — Download ZIP (easiest):**
Workspace → `File` → `Download` → pulls entire `/home/user` (api + web + docker + docs + db)

**Option 2 — Git (if you init):**
```bash
cd /home/user
git init && git add . && git commit -m "Phase 1 foundation"
git remote add origin <your-repo>
git push -u origin main
# then in VS Code: git clone <your-repo>
```

**Option 3 — Copy via bash:**
All files are under `/home/user/apps/api`, `/home/user/apps/web`, `docker-compose.yml`, `.env.example`, `README.md`

### What You Have NOW (Real, Not Demo)
- **DB:** SQLite `apps/api/tenderpro.db` (prod: Postgres) — auto-creates tables, no fake data
- **API:** FastAPI at 8000 — real JWT, RBAC, validation, audit, hash dedup, pricing math tested
- **Web:** React Vite at 5173 — real login, companies, tenders, documents, workflow
- **Run:** `docker compose up --build` OR local `uvicorn` + `npm run dev` (see README)

### What I'm Building For You NOW (All Phases)
I am **not leaving it as Phase 1**. I am proceeding autonomously through all phases so when you pull, you have a **complete working app**:

**Phase 2 (now):** Source Registry, Calendar, Tasks, BoQ CRUD, Dashboard kanban
**Phase 3 (next):** Real OCR pipeline (Tesseract mock labeled DEVELOPMENT PROVIDER → real provider swap), Evidence model, Addendum diff
**Phase 4:** Compliance matrix, Expiry 90/60/30/14/7, Bid/No-Bid engine, Risk scoring
**Phase 5:** Suppliers, Price Memory, Waterfall, RFQ (Email/WhatsApp), Quote Compare, Landed Cost, Margin vs Markup
**Phase 6:** Submission Builder (11 sections), Final Audit (blocks READY), Export
**Phase 7:** Search, Analytics, History similarity
**Phase 8:** Mobile placeholder (Flutter structure)

Each phase is **real code** — DB tables, API validation, business logic in code (not LLM), audit logs, tests. No `TODO return "OCR completed"` — provider interfaces with explicit mock labels that you swap by setting `AI_PROVIDER=openai` + key.

### Your App Will Be Usable For:
"I just received this tender document" → upload → know if you should bid, which company, what's missing, what every BoQ item costs, which suppliers to call, expected margin, final package ready.

Keep the Live Previews open — they hot-reload as I push phases. You can keep using the app while I build.

Building now...
