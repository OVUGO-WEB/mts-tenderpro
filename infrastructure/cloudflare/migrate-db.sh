#!/usr/bin/env bash
# MTS TenderPro AI — Cloud Database Migration
# Applies Alembic migrations to external PostgreSQL (Neon/Supabase/etc.)
set -euo pipefail

echo "╔══════════════════════════════════════════════════════════╗"
echo "║  MTS TenderPro AI — Cloud DB Migration                 ║"
echo "╚══════════════════════════════════════════════════════════╝"

# ── Check prerequisites ──
if [ -z "${DATABASE_URL:-}" ]; then
  echo "❌ DATABASE_URL not set. Export it first:"
  echo "   export DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/tenderpro"
  exit 1
fi

echo ""
echo "📊 Target: ${DATABASE_URL%%@*}@... (credentials hidden)"

# ── Install dependencies ──
echo ""
echo "📦 Installing dependencies..."
cd "$(dirname "$0")/../../.."
cd apps/api
pip install -r requirements.txt -q

# ── Run Alembic migrations ──
echo ""
echo "🗄️  Running Alembic migrations..."
cd apps/api
alembic upgrade head

# ── Seed initial data ──
echo ""
echo "🌱 Seeding initial data..."
python -c "
from app.database import create_tables, SessionLocal
from app.models.user import User
from app.core.security import hash_password

db = SessionLocal()
if not db.query(User).filter(User.email == 'admin@tenderpro.local').first():
    admin = User(
        email='admin@tenderpro.local',
        password_hash=hash_password('Admin123!'),
        full_name='MTS Admin',
        is_superuser=True,
        is_active=True,
    )
    db.add(admin)
    db.commit()
    print('  ✓ Admin user created: admin@tenderpro.local / Admin123!')
else:
    print('  ✓ Admin user already exists')
db.close()
"

echo ""
echo "✓ Migration complete!"
echo ""
echo "Next steps:"
echo "  1. Set DATABASE_URL as a Cloudflare secret:"
echo "     echo \"$DATABASE_URL\" | wrangler secret put DATABASE_URL"
echo "  2. Deploy backend: wrangler deploy"
