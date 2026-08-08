# Railway Deployment — MTS TenderPro AI

## Quick Deploy

```bash
# 1. Install Railway CLI
npm install -g @railway/cli --foreground-scripts

# 2. Authenticate
railway login

# 3. Link project (first time)
railway link

# 4. Add databases
railway add --plugin postgres
railway add --plugin redis

# 5. Set environment variables
railway variables --set "APP_ENV=production"
railway variables --set "SECRET_KEY=$(openssl rand -hex 32)"
railway variables --set "JWT_SECRET=$(openssl rand -hex 32)"
railway variables --set "ENCRYPTION_KEY=$(openssl rand -hex 32)"

# 6. Deploy
railway up

# 7. Run migrations
railway run "cd apps/api && alembic upgrade head"

# 8. Seed (optional)
railway run "cd apps/api && python -m app.seeds.seed"
```

## Services

| Service | Port | Builder | Source |
|---------|------|---------|--------|
| tenderpro-api | 8000 (internal) | Dockerfile (Python 3.11) | apps/api/Dockerfile.railway |
| tenderpro-web | 80 | Dockerfile (Nginx) | apps/web/Dockerway.railway |

## Databases

- **PostgreSQL 16** — Railway plugin, `DATABASE_URL` auto-injected
- **Redis 7** — Railway plugin, `REDIS_URL` auto-injected

## Environment Variables

See `.env.railway.example` for full list. Critical:

| Variable | Required | Notes |
|----------|----------|-------|
| `DATABASE_URL` | Auto | Railway injects from plugin |
| `REDIS_URL` | Auto | Railway injects from plugin |
| `SECRET_KEY` | YES | 32+ chars, generate with `openssl rand -hex 32` |
| `JWT_SECRET` | YES | 32+ chars, different from above |
| `ENCRYPTION_KEY` | YES | 32+ chars, for Fernet |
| `CORS_ORIGINS` | YES | Set to Railway domain + custom domain |

## Custom Domain

1. Railway dashboard > tenderpro-web > Settings > Domains
2. Add `tenderpro.com.na`
3. Configure DNS: CNAME → `your-project.up.railway.app`

## Troubleshooting

```bash
# Check status
railway status

# View logs
railway logs --service tenderpro-api
railway logs --service tenderpro-web

# SSH into service
railway shell --service tenderpro-api

# Restart
railway restart --service tenderpro-api
```
