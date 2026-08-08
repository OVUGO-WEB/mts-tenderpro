# Offline Sync Engine — §47

**MTS TenderPro AI — Personal Edition**
**NAD | Africa/Windhoek | Namibia Only | Private Edition**

> **Governing business rule (§57.3):** *Never silently resolve conflicts.*
> The sync engine is therefore **conservative by design**: when the field in conflict has
> commercial meaning (price, quantity, margin, bid decision, submission state) the engine
> **refuses to resolve** and escalates to a human. Auto-resolution is only permitted for
> classes of data where a deterministic rule provably cannot lose operator intent.

---

## 1. Purpose & Scope

Namibian tender work happens in places with no connectivity — site visits in the //Kharas
region, procurement offices with dead Wi-Fi, a bakkie between Windhoek and Walvis Bay. The
operator must be able to:

| Offline capability | Write? | Conflict class |
|---|---|---|
| View downloaded tenders | read-only | — |
| Camera scan documents (batch, 40+ pages) | create | append-only |
| Review BoQ, enter unit prices | update | **commercial — manual** |
| Add notes / annotations | create | append-only |
| Record phone-confirmed supplier prices | create | **commercial — manual** |
| Queue RFQ drafts | create | append-only (send is server-side) |
| View deadlines / calendar | read-only | — |
| Mark a document read, star a tender | update | device-local |
| Change tender status / bid decision | update | **commercial — manual** |

Explicitly **out of scope for offline write** (§57.4, §57.10):
- Final bid submission (`READY → SUBMITTED`) — requires online human approval.
- Award capture, banking detail changes, user/role changes.
- Any AI extraction acceptance — evidence must be reviewed online.

---

## 2. Architecture Overview

### 2.1 Layers

```
┌──────────────────────────────────────────────────────────────┐
│  UI (Flutter widgets)                                        │
│  reads local truth, shows SyncStatus badge per entity        │
└───────────────┬──────────────────────────────────────────────┘
                │ optimistic write
┌───────────────▼──────────────────────────────────────────────┐
│  Repository layer                                            │
│  1. write shadow record to Hive box (immediately visible)    │
│  2. enqueue SyncOperation (durable, ordered)                 │
└───────────────┬──────────────────────────────────────────────┘
                │
┌───────────────▼──────────────────────────────────────────────┐
│  OfflineDb (Hive)                                            │
│  boxes: entities, sync_queue, conflicts, sync_meta, blobs    │
└───────────────┬──────────────────────────────────────────────┘
                │ drained by
┌───────────────▼──────────────────────────────────────────────┐
│  SyncService                                                 │
│  scheduler · connectivity gate · backoff · conflict router   │
└───────────────┬──────────────────────────────────────────────┘
                │ SyncTransport (interface)
       ┌────────┴─────────┐
┌──────▼────────┐  ┌──────▼──────────────┐
│ RestTransport │  │ BatchSyncTransport  │
│ (implemented  │  │ (§6 contract —      │
│  today, uses  │  │  DEVELOPMENT — API  │
│  /api/v1/*)   │  │  not yet built)     │
└──────┬────────┘  └──────┬──────────────┘
       └────────┬─────────┘
┌───────────────▼──────────────────────────────────────────────┐
│  FastAPI — source of truth. Transactional. Audited.          │
└──────────────────────────────────────────────────────────────┘
```

> **Provider honesty (§48):** `BatchSyncTransport` targets the `/api/v1/sync/*` contract in
> §6, which is **not implemented on the backend yet**. It is registered as
> `DEVELOPMENT PROVIDER` and the app ships defaulting to `RestTransport`, which drives the
> real, existing per-resource endpoints (`PUT /api/v1/tenders/{id}`,
> `POST /api/v1/tenders/{id}/documents`, `PUT /api/v1/boq/items/{id}`, …). No fake success
> is ever reported: an unavailable transport surfaces as `SyncStatus.failed`.

### 2.2 Local record shape

Every synced entity carries sync metadata alongside its business fields:

```
LocalEntity
  entityType      "tender" | "boq_item" | "document" | "supplier_quote" | "note" | ...
  localId         client-generated UUIDv4 — stable forever
  serverId        UUID assigned by API on first successful CREATE (null until then)
  data            Map<String, dynamic>   business payload
  baseVersion     int    server version this record was branched from
  baseUpdatedAt   DateTime (UTC) server updated_at at branch time
  localLamport    int    device logical clock, ++ on every local mutation
  dirtyFields     Set<String>  only these are pushed (enables field-level merge)
  syncState       synced | pending | inFlight | conflicted | failed
```

`localId` — never `serverId` — is the primary key in Hive. This makes offline creates
first-class: the record exists, is referenceable by children (a BoQ item created offline can
belong to a tender created offline), and is later *aliased* to a `serverId` rather than
rewritten. The alias table lives in the `sync_meta` box so foreign keys can be rewritten at
push time.

---

## 3. Conflict Detection

### 3.1 Why not pure last-write-wins

Pure LWW loses data silently. If the operator prices BoQ item 14 at N$ 4 200 in the field
while the same item is repriced to N$ 3 850 at the office, LWW picks one by clock and the
other disappears — a direct violation of §57.3 and a real path to a losing bid. Wall clocks
on Android devices are also untrustworthy (manual timezone edits, drift, Africa/Windhoek DST
history), so a timestamp comparison alone cannot even be relied on for *ordering*.

### 3.2 Hybrid detector: server version + device Lamport clock

Detection uses a **two-part version vector** — not a full N×N vector, because there is
exactly one server and a small number of operator devices, so `(serverVersion, deviceId,
localLamport)` is sufficient and cheap.

```
client holds:  base = (baseVersion, baseUpdatedAt)   snapshot it branched from
               local = (localLamport)                 count of unpushed local mutations
server holds:  current = (version, updated_at, last_writer)
```

Push carries `base_version`. The server compares:

| Condition | Meaning | Outcome |
|---|---|---|
| `base_version == current.version` | client branched from HEAD | **fast-forward**, apply, `version++` |
| `base_version < current.version` and changed field sets are **disjoint** | concurrent but non-overlapping | **field merge**, apply, `version++` |
| `base_version < current.version` and field sets **intersect** with equal values | idempotent replay | **no-op**, return current |
| `base_version < current.version` and field sets **intersect** with differing values | true conflict | **409**, no write |
| `base_version > current.version` | impossible / restored backup | **409 diverged**, force pull |

`updated_at` is carried for **display and audit only** ("your version 14:32, office version
15:07"), never as the arbiter. This keeps the engine correct on a device with a wrong clock.

### 3.3 Tombstones

Deletes are soft (`is_archived` / `is_active`) and versioned like any other field, so
delete-vs-update is detected by the same rule rather than special-cased. A delete that
conflicts with a remote update is always `MANUAL_REVIEW`.

### 3.4 Blob (scan) deduplication

Captured pages are hashed SHA-256 on-device before queueing. The backend already dedups by
`hash_sha256` on `tender_documents`, so a retried upload that partially succeeded returns the
existing document instead of creating a duplicate. Uploads are therefore **idempotent by
content hash**, and the queue may retry them freely.

---

## 4. Conflict Resolution Strategy

Resolution policy is a property of the **field**, not of the entity. Each field belongs to
one of four classes:

| Class | Rule | Rationale | Examples |
|---|---|---|---|
| **A — Commercial** | `MANUAL_REVIEW`. Never auto-resolved. Both values preserved. Entity locked to `conflicted`. | §57.3, §57.10 — money and go/no-go decisions need a human | `unit_price`, `total_price`, `quantity`, `vat_included`, `bid_decision`, `bid_score`, `estimated_value`, `status`, margin/markup, landed-cost inputs |
| **B — Append-only** | **Union merge.** Both survive. No conflict is possible. | Adding is not overwriting | scanned pages, documents, notes, annotations, photos, queued RFQ drafts, audit entries |
| **C — Device-local** | **Client wins** (LWW by Lamport). Not pushed unless dirty. | Purely presentational; losing it costs nothing | `is_starred`, `last_viewed_at`, read flags, local sort/filter prefs, draft text not yet committed |
| **D — Server-authoritative** | **Server wins.** Local copy overwritten on pull; client writes rejected. | Computed server-side; client cannot be right | `ocr_status`, `ocr_confidence`, extracted evidence, `risk_score`, analytics rollups, compliance verdicts, `created_at`, `version` |

**Consequences of the class model**

- A single push may be *partially* applied: class B and C fields land, class A fields bounce
  to a conflict record. The response reports `applied_fields` and `conflicted_fields`
  separately — the client must not assume all-or-nothing.
- Class A conflicts create a **`SyncConflict`** record shown in a dedicated *Conflicts*
  screen. The operator sees, side by side: field, local value, server value, local timestamp,
  server timestamp, server last-writer. Choices: **Keep mine**, **Keep server**, **Enter new
  value**. There is no "auto" button.
- Every resolution writes an audit log entry (`action=SYNC_CONFLICT_RESOLVED`,
  `ai_origin=HUMAN`) with both candidate values — §57.6, §57.7.
- Nothing in the engine may call an LLM to pick a winner (§57.7).

**Worked example**

```
Field                base   local (device)     server (office)   class  outcome
closing_date         v7     —                  2026-09-02        D      server wins, pulled
unit_price(item 14)  v7     4200.00            3850.00           A      CONFLICT → operator
notes                v7     "+site visit ok"   "+need SSC cert"  B      merged, both kept
is_starred           v7     true               false             C      client wins (true)
ocr_status           v7     —                  DONE              D      server wins
```

Result: one conflict card, everything else settled. Tender shows badge
`1 conflict — review required`, and the BoQ row for item 14 is amber-locked until resolved.

---

## 5. Sync Flow

### 5.1 Full cycle

```
                        ┌──────────────────┐
                        │  Local mutation  │
                        │  (offline or on) │
                        └────────┬─────────┘
                                 │ optimistic write + localLamport++
                        ┌────────▼─────────┐
                        │  Hive: entities  │  ← UI reads here, always
                        └────────┬─────────┘
                                 │ enqueue
                        ┌────────▼─────────┐
                        │ Hive: sync_queue │  durable · FIFO per entity
                        └────────┬─────────┘
                                 │
                    ┌────────────▼─────────────┐
                    │  SyncService.tick()      │
                    │  trigger: connectivity   │
                    │           app resume     │
                    │           periodic 90s   │
                    │           manual pull    │
                    └────────────┬─────────────┘
                                 │
                     online? ────┴──── no ──► sleep, keep queue
                        │ yes
              ┌─────────▼──────────┐
              │  PHASE 1 — PULL    │  GET changes since cursor
              │  server → local    │  class D overwritten
              └─────────┬──────────┘  class A/B/C left for push-time compare
                        │
              ┌─────────▼──────────┐
              │  PHASE 2 — PUSH    │  drain queue, oldest first
              │  local → server    │  send base_version + dirty fields only
              └─────────┬──────────┘
                        │
        ┌───────────────┼────────────────┬──────────────────┐
        │               │                │                  │
    200 OK          200 MERGED        409 CONFLICT      5xx / timeout
        │               │                │                  │
  apply serverId   apply merged     write SyncConflict   attempt++
  version=srv      version=srv      entity→conflicted    schedule retry
  dirty.clear()    dirty.clear()    BLOCK further pushes  with backoff
  state=synced     state=synced     for that entity           │
        │               │                │                  │
        └───────┬───────┘                │            attempts>=8?
                │                        │              │      │
       ┌────────▼────────┐               │             no     yes
       │ PHASE 3 — ACK   │               │              │      │
       │ advance cursor  │               │           requeue  state=failed
       │ prune queue     │               │                    surface to UI
       └────────┬────────┘               │
                │                ┌───────▼─────────┐
       ┌────────▼────────┐       │ Conflicts screen│
       │  state: idle    │       │ HUMAN chooses   │
       │  badge: synced  │       │ keep/keep/new   │
       └─────────────────┘       └───────┬─────────┘
                                         │ resolution enqueued
                                         │ as fresh op @ server version
                                         └──────► back to PHASE 2
```

### 5.2 Ordering guarantees

- **Per-entity FIFO.** Operations on one entity are strictly ordered; a conflicted entity
  blocks its own queue but never the global queue.
- **Parent-before-child.** The queue is topologically ordered by dependency
  (`tender → boq_item → supplier_quote`). A child whose parent still lacks a `serverId` is
  deferred, not failed.
- **At-least-once with idempotency.** Every operation carries a client-generated
  `operationId` (UUIDv4). The server is expected to dedupe on it; blob uploads additionally
  dedupe on SHA-256. Retries are therefore safe.

### 5.3 Retry & backoff

Exponential backoff with full jitter, capped:

```
delay(n) = min(BASE * 2^n, MAX) * random(0.5 .. 1.0)
BASE = 2s,  MAX = 15min,  MAX_ATTEMPTS = 8
```

| attempt | nominal delay | jittered range |
|---|---|---|
| 1 | 2s | 1s – 2s |
| 2 | 4s | 2s – 4s |
| 3 | 8s | 4s – 8s |
| 4 | 16s | 8s – 16s |
| 5 | 32s | 16s – 32s |
| 6 | 64s | 32s – 64s |
| 7 | 128s | 64s – 128s |
| 8 | 256s | 128s – 256s |

Retry classification:

| Signal | Retryable | Note |
|---|---|---|
| network unreachable, DNS, socket timeout | yes | does not consume an attempt when offline — the gate holds the queue instead |
| 408, 425, 429, 500, 502, 503, 504 | yes | honours `Retry-After` when present |
| 409 conflict | no | routed to conflict store |
| 400, 422 validation | no | `failed` — payload is wrong, retrying cannot help |
| 401 | no, once | triggers a single token refresh, then re-queues; a second 401 → `failed`, prompt login |
| 403 RBAC | no | `failed`, surfaced |
| 413 too large | no | `failed`, suggest re-scan at lower resolution |

Attempts are only consumed on a *server-attributable* failure. Being offline for three days
never burns the budget.

---

## 6. API Contract

> **Status: PROPOSED — not yet implemented on the FastAPI backend.**
> The mobile client works today against the existing per-resource REST endpoints via
> `RestTransport`. This section is the target contract for `BatchSyncTransport`, to be built
> as `apps/api/app/routers/sync.py`. Until it exists, `/api/v1/sync/*` returns 404 and the
> client stays on `RestTransport`.

All endpoints require `Authorization: Bearer <jwt>` and are scoped to the authenticated
user's companies. All timestamps are RFC 3339 UTC. All money is NAD, string-encoded decimal
(never float — §57.7).

### 6.1 `GET /api/v1/sync/pull`

Delta download.

```
GET /api/v1/sync/pull?cursor=<opaque>&entities=tender,boq_item,document&limit=200
```

| Param | Type | Notes |
|---|---|---|
| `cursor` | string, optional | opaque; omit for initial full sync |
| `entities` | csv, optional | default: all offline-eligible types |
| `limit` | int, default 200, max 1000 | |

```jsonc
200 OK
{
  "cursor": "eyJ0cyI6IjIwMjYtMDgtMDhUMDk6MTQ6MDBaIiwiaWQiOiJhMS4uLiJ9",
  "has_more": false,
  "server_time": "2026-08-08T09:14:02Z",
  "changes": [
    {
      "entity_type": "boq_item",
      "server_id": "6f1c…",
      "version": 9,
      "updated_at": "2026-08-08T09:02:11Z",
      "last_writer": "admin@tenderpro.local",
      "deleted": false,
      "data": {
        "tender_id": "b2a7…",
        "item_number": "14",
        "description": "PVC Pipe 110mm Class 9",
        "unit": "m",
        "quantity": "1200.000",
        "unit_price": "3850.00",
        "status": "PRICED"
      }
    }
  ]
}
```

The cursor is monotonic and opaque (`updated_at` + tiebreak id). Clients persist it and must
treat it as a token, not parse it.

### 6.2 `POST /api/v1/sync/push`

Batch upload with per-operation results. **Partial success is normal** — HTTP `200` with a
per-op `status` array; the batch is not a transaction across entities (each operation is
individually transactional).

```jsonc
POST /api/v1/sync/push
{
  "device_id": "and-9f2c-…",
  "client_time": "2026-08-08T09:13:58Z",
  "operations": [
    {
      "operation_id": "3b9e…",          // idempotency key
      "entity_type": "boq_item",
      "local_id": "c88f…",
      "server_id": "6f1c…",             // null for CREATE
      "op": "UPDATE",                   // CREATE | UPDATE | DELETE
      "base_version": 7,
      "base_updated_at": "2026-08-07T16:40:00Z",
      "local_lamport": 3,
      "fields": { "unit_price": "4200.00" }   // dirty fields only
    }
  ]
}
```

```jsonc
200 OK
{
  "server_time": "2026-08-08T09:14:02Z",
  "results": [
    {
      "operation_id": "3b9e…",
      "status": "CONFLICT",             // APPLIED | MERGED | CONFLICT | REJECTED | DUPLICATE
      "server_id": "6f1c…",
      "version": 9,
      "applied_fields": [],
      "conflicted_fields": ["unit_price"],
      "conflict_id": "e41a…",
      "server_state": {
        "unit_price": "3850.00",
        "updated_at": "2026-08-08T09:02:11Z",
        "last_writer": "admin@tenderpro.local"
      }
    }
  ]
}
```

| `status` | Client action |
|---|---|
| `APPLIED` | set `serverId`/`version`, clear dirty, `synced` |
| `MERGED` | same, plus re-read merged `server_state` |
| `DUPLICATE` | idempotent replay — treat as `APPLIED` |
| `CONFLICT` | write `SyncConflict`, entity → `conflicted`, stop pushing that entity |
| `REJECTED` | `failed` + `reason`; never silently drop |

### 6.3 `POST /api/v1/sync/blobs`

`multipart/form-data` scan/document upload — one file per request (resumable-friendly).

```
fields: operation_id, entity_type, parent_local_id, parent_server_id,
        page_number, sha256, captured_at, file
```

```jsonc
201 Created  { "server_id": "d0a1…", "version": 1, "deduplicated": false }
200 OK       { "server_id": "d0a1…", "version": 1, "deduplicated": true  }   // hash already present
```

### 6.4 `GET /api/v1/sync/conflicts` · `POST /api/v1/sync/conflicts/{id}/resolve`

```jsonc
POST /api/v1/sync/conflicts/e41a…/resolve
{
  "resolution": "KEEP_LOCAL",   // KEEP_LOCAL | KEEP_SERVER | MANUAL
  "field_values": { "unit_price": "4050.00" },   // required when MANUAL
  "resolved_by": "admin@tenderpro.local",
  "reason": "Confirmed with supplier by phone 2026-08-08"
}
```

```jsonc
200 OK { "server_id": "6f1c…", "version": 10, "audit_log_id": "77c2…" }
```

The server writes an `audit_logs` row with `previous_values`, `new_values`, `ai_origin=HUMAN`
and the supplied `reason`. Resolution is **only** ever performed by this endpoint — the push
path can never resolve a class A conflict.

### 6.5 `GET /api/v1/sync/status`

Cheap reachability + drift probe used by the connectivity gate.

```jsonc
200 OK
{
  "server_time": "2026-08-08T09:14:02Z",
  "clock_skew_tolerated_seconds": 300,
  "cursor_valid": true,
  "pending_server_side": 0
}
```

`cursor_valid: false` (e.g. after a restore from backup, §46) forces the client to discard
its cursor and perform a full re-pull, preserving all local pending operations.

---

## 7. Data Models — Sync Queue

Hive boxes and their type adapters (`typeId` reserved 10–14).

### 7.1 `sync_queue` — `SyncOperation` (typeId 10)

| Field | Type | Notes |
|---|---|---|
| `operationId` | String | UUIDv4, idempotency key |
| `entityType` | String | `tender`, `boq_item`, `document`, `supplier_quote`, `note`, `rfq_draft` |
| `localId` | String | client PK |
| `serverId` | String? | null until first CREATE succeeds |
| `op` | String | `CREATE` `UPDATE` `DELETE` `UPLOAD` |
| `payload` | Map | dirty fields only (or blob descriptor for `UPLOAD`) |
| `baseVersion` | int | server version branched from; 0 for CREATE |
| `baseUpdatedAt` | DateTime? | display/audit only |
| `localLamport` | int | device logical clock at enqueue |
| `dependsOnLocalId` | String? | parent that must gain a `serverId` first |
| `createdAt` | DateTime | enqueue time (UTC) |
| `attempts` | int | server-attributable failures only |
| `nextAttemptAt` | DateTime? | backoff gate |
| `lastError` | String? | human-readable, shown in UI |
| `status` | String | `pending` `inFlight` `conflicted` `failed` `done` |

Index strategy: Hive is a key-value store, so `sync_queue` keys are
`"{createdAtMicros}:{operationId}"`, giving natural FIFO iteration without a secondary index.
A small in-memory map `localId → List<key>` maintains per-entity ordering.

### 7.2 `conflicts` — `SyncConflict` (typeId 11)

| Field | Type |
|---|---|
| `conflictId` | String |
| `entityType`, `localId`, `serverId` | String |
| `field` | String |
| `localValue`, `serverValue` | dynamic |
| `localLamport`, `baseVersion`, `serverVersion` | int |
| `localUpdatedAt`, `serverUpdatedAt` | DateTime |
| `serverLastWriter` | String? |
| `fieldClass` | `A` \| `B` \| `C` \| `D` |
| `detectedAt` | DateTime |
| `resolution` | `PENDING` \| `KEEP_LOCAL` \| `KEEP_SERVER` \| `MANUAL` |
| `resolvedValue` | dynamic? |
| `resolvedAt`, `resolvedBy`, `reason` | — |

### 7.3 `sync_meta` — singleton `SyncState` (typeId 12)

| Field | Type | Notes |
|---|---|---|
| `deviceId` | String | stable UUID, generated once |
| `cursor` | String? | opaque pull cursor |
| `lamport` | int | device logical clock |
| `lastPullAt`, `lastPushAt`, `lastSuccessAt` | DateTime? | |
| `idAliases` | Map<String,String> | `localId → serverId` |
| `phase` | String | `idle` `pulling` `pushing` `conflicted` `offline` `error` |

### 7.4 `entities` — shadow store

Key `"{entityType}:{localId}"` → `LocalEntity` (typeId 13). This is the **only** source the
UI reads, so the app renders identically online and offline.

### 7.5 `blobs`

Key `sha256` → file path under `path_provider` app-documents dir. Captured pages are written
to disk (not into Hive) and referenced by hash, keeping the box small.

---

## 8. Sync Status Tracking

Two levels of status, both observable:

**Global** (`SyncService.statusStream` → `SyncStatusSnapshot`):

```
phase           idle | offline | pulling | pushing | conflicted | error
pendingCount    operations awaiting push
inFlightCount   currently on the wire
conflictCount   unresolved class A conflicts
failedCount     exhausted / non-retryable
lastSuccessAt   last fully-clean cycle
nextAttemptAt   when the scheduler will next wake
```

Rendered in the dashboard header — the scaffold's static
`"Offline queue: 0 • Sync: idle"` becomes live.

**Per-entity** (`LocalEntity.syncState`): drives a badge on each row, using the platform
colour tokens — GREEN `synced`, BLUE `pending`/`inFlight`, AMBER `conflicted`, RED `failed`.
A conflicted BoQ row is read-only until the operator resolves it, so a stale price can never
be carried into a submission.

---

## 9. Security & Audit

- JWT is stored in `flutter_secure_storage` (Keychain / Android Keystore), never in Hive.
- Hive boxes containing tender or pricing data are opened with `HiveAesCipher`; the 256-bit
  key lives in secure storage. Losing the device does not leak the pipeline.
- Banking details, MFA secrets and user management are **never** cached offline.
- The device performs no authorization decisions. RBAC is enforced server-side on every push;
  a `403` is a hard failure, not a retry.
- Every applied push and every conflict resolution produces a server `audit_logs` row
  carrying `device_id`, `operation_id`, previous and new values, and `ai_origin=HUMAN`.
- Local queue and conflict history are purged on logout.

---

## 10. Testing Strategy

| Layer | Tests |
|---|---|
| Backoff | delay monotonic, capped at `MAX`, jitter within `0.5×–1.0×`, attempts exhaust at 8 |
| Detector | fast-forward, disjoint merge, idempotent replay, true conflict, diverged base |
| Field classes | every class A field escalates; class B unions; class C client-wins; class D server-wins |
| Queue | FIFO per entity, parent-before-child, conflicted entity blocks only itself |
| Idempotency | duplicate `operation_id` → `DUPLICATE`, no double write; blob hash dedup |
| Offline gate | 3 days offline consumes zero attempts; queue survives app kill (Hive reopen) |
| Resolution | `KEEP_LOCAL` / `KEEP_SERVER` / `MANUAL` each produce exactly one audit entry |
| Clock abuse | device clock set 2 days back still orders correctly (Lamport, not wall clock) |

---

## 11. Implementation Status

| Component | File | Status |
|---|---|---|
| Design | `docs/offline-sync.md` | ✅ this document |
| Sync models | `apps/mobile/lib/models/sync_models.dart` | ✅ implemented |
| Backoff policy | `apps/mobile/lib/services/backoff.dart` | ✅ implemented |
| Conflict detection & field classes | `apps/mobile/lib/services/conflict.dart` | ✅ implemented |
| Offline store | `apps/mobile/lib/services/offline_db.dart` | ✅ Hive + in-memory (tests) |
| Transport interface | `apps/mobile/lib/services/sync_transport.dart` | ✅ interface + `RestTransport` |
| Sync engine | `apps/mobile/lib/services/sync_service.dart` | ✅ implemented |
| Engine tests | `apps/mobile/test/sync_engine_test.dart` | ✅ written — **not yet executed** |
| Live status bar | `apps/mobile/lib/main.dart` | ✅ `SyncStatusBar` wired to `statusStream` |
| Batch sync API | `apps/api/app/routers/sync.py` | ⬜ **not built** — §6 is the contract |
| Conflicts screen | `apps/mobile/lib/screens/conflicts.dart` | ⬜ not built |
| Hive encryption key wiring | `flutter_secure_storage` | ⬜ not built (`cipher` param exists) |

> **Verification caveat:** no Dart/Flutter SDK is installed on the current development
> machine, so `flutter analyze` and `flutter test` have **not** been run against this code.
> The sources were verified structurally (delimiter/string balance, import graph, Dart 3
> switch-scope rules) but must be compiled before being trusted. Run:
>
> ```bash
> cd apps/mobile && flutter pub get && flutter analyze && flutter test
> ```

**Next steps:** run the analyzer and test suite, build `apps/api/app/routers/sync.py` to §6,
then the Conflicts screen. Until the batch API exists the engine runs on `RestTransport`
against the endpoints that are already live.
