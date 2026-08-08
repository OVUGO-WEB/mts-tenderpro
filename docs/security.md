# MTS TenderPro AI — Security Architecture

## Authentication & Authorization

- **JWT tokens** with configurable expiry (default: 24h)
- **bcrypt12** password hashing
- **RBAC**: `owner` (full access) and `tender_manager` (limited)
- **MFA/TOTP** support (§56 enterprise hardening)

## Data Protection

### Encryption at Rest
- Banking details: Fernet (AES-128-CBC) via `ENCRYPTION_KEY`
- Backups: Optional AES-256-CBC via `ENCRYPTION_KEY`
- Documents: SHA256 deduplication, validated MIME types

### Encryption in Transit
- TLS via reverse proxy (nginx/traefik)
- CORS whitelist enforced

## Input Validation

- **Pydantic schemas** for all endpoints (server-side)
- **File upload**: MIME whitelist, 50MB limit, malware scan
- **SQL injection**: Parameterized queries via SQLAlchemy
- **XSS**: React auto-escaping + no `dangerouslySetInnerHTML`

## Rate Limiting

- Configurable per-minute limit (default: 60)
- Per-IP tracking via middleware
- Exemptions for `/health` and `/docs`

## API Security

- **No secrets in responses** (banking always encrypted)
- **Owner-scoped queries** (users can only access their own data)
- **Audit logging** on all mutations (user, time, old/new, source)

## File Upload Security

```
1. MIME type validation (whitelist)
2. Size limit check (50MB)
3. Malware scan (§45 enterprise security)
4. SHA256 hash deduplication
5. Storage in isolated directory
```

## Vulnerability Mitigation

| Threat | Mitigation |
|--------|-----------|
| SQL Injection | SQLAlchemy parameterized queries |
| XSS | React auto-escaping |
| CSRF | JWT + CORS whitelist |
| Brute force | Rate limiting + bcrypt |
| Data exposure | Owner-scoped queries |
| File upload | MIME validation + malware scan |
| Secrets leak | Encryption at rest |

## Environment Security

```
SECRET_KEY=          # 32+ chars, generate per deployment
JWT_SECRET=          # 32+ chars, different from SECRET_KEY
ENCRYPTION_KEY=      # 32-byte base64 Fernet key
POSTGRES_PASSWORD=   # Strong password for production
```
