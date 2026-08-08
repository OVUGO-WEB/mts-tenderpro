# MTS TenderPro AI — API Reference

## Authentication

All endpoints require `Authorization: Bearer <token>`.

```
POST /api/v1/auth/register  → { access_token, token_type, user }
POST /api/v1/auth/login     → { access_token, token_type, user }
GET  /api/v1/auth/me        → { id, email, full_name, role }
```

## Core Endpoints

### Tenders

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/tenders` | List (paginated, filter by status/company) |
| `POST` | `/api/v1/tenders` | Create |
| `GET` | `/api/v1/tenders/{id}` | Get one |
| `PUT` | `/api/v1/tenders/{id}` | Update (incl. status transition) |
| `POST` | `/api/v1/tenders/{id}/documents` | Upload document |
| `GET` | `/api/v1/tenders/{id}/documents` | List documents |
| `POST` | `/api/v1/tenders/{id}/ocr` | Trigger OCR pipeline |

### AI Decision Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/tenders/{id}/bid-decision` | Evaluate (no persist) |
| `POST` | `/api/v1/tenders/{id}/bid-decision` | Evaluate + persist |
| `GET` | `/api/v1/tenders/{id}/company-match` | Ranked company matches |
| `GET` | `/api/v1/tenders/{id}/risk` | Full risk assessment |
| `POST` | `/api/v1/tenders/{id}/risk` | Risk assessment + persist |

### Pricing & Suppliers

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/suppliers` | List suppliers |
| `POST` | `/api/v1/suppliers` | Create supplier |
| `GET` | `/api/v1/suppliers/quotes/search` | Search price quotes |
| `GET` | `/api/v1/prices/search` | Price history search |
| `POST` | `/api/v1/prices/history` | Add price history |
| `POST` | `/api/v1/prices/history/import` | Import quotes to history |
| `GET` | `/api/v1/pricing/explainer` | Pricing explanation |

### Version & Addendum Intelligence (§13)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/tenders/{id}/versions` | List document versions |
| `POST` | `/api/v1/tenders/{id}/versions/compare` | Compare versions |
| `GET` | `/api/v1/tenders/{id}/addenda` | List addenda |
| `POST` | `/api/v1/tenders/{id}/addenda/detect` | Detect addenda |
| `POST` | `/api/v1/tenders/{id}/addenda/{aid}/rerun` | Trigger re-run |

### Observability (§55)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/metrics` | Prometheus-compatible metrics |
| `GET` | `/api/v1/metrics/json` | JSON metrics |
| `GET` | `/api/v1/health/detailed` | Extended health + metrics |

### Backup (§46)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/backups` | Create backup |
| `GET` | `/api/v1/backups` | List backups |
| `POST` | `/api/v1/backups/verify` | Verify backup |
| `POST` | `/api/v1/backups/cleanup` | Remove old backups |
| `GET` | `/api/v1/backups/status` | Backup system status |

## Response Codes

| Code | Meaning |
|------|---------|
| `200` | Success |
| `201` | Created |
| `204` | No content (delete) |
| `400` | Bad request |
| `401` | Unauthorized |
| `403` | Forbidden |
| `404` | Not found |
| `409` | Conflict (duplicate) |
| `429` | Rate limited |
| `500` | Server error |
