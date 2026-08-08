# MTS TenderPro Mobile — Flutter Offline-First

**Namibia Private • NAD • Africa/Windhoek**

Offline capabilities (§47):
- View downloaded tenders
- Camera scanner (edge detection, deskew, blur/shadow, batch capture)
- OCR queued
- View company docs
- Review BoQ, enter prices, add notes
- View deadlines, record phone-confirmed prices, queue RFQs
- GPS/navigation

Sync: `LOCAL DATA → SYNC QUEUE → CONFLICT DETECTION → SERVER → CONFIRMATION` — never silently overwrite.

**Design:** see [`docs/offline-sync.md`](../../docs/offline-sync.md) for the full §47 spec —
conflict classes, sync flow, queue models and the API contract.

## Structure
```
lib/
  main.dart                     // dashboard + live SyncStatusBar
  models/
    sync_models.dart            // SyncOperation, LocalEntity, SyncConflict, SyncMeta
  services/
    sync_service.dart           // the engine: pull → push → ack, conflicts, retry
    conflict.dart               // field classes + version-vector detection
    backoff.dart                // exponential backoff w/ full jitter, retry verdicts
    offline_db.dart             // Hive store (+ in-memory store for tests)
    sync_transport.dart         // RestTransport (live) | BatchSyncTransport (dev)
  screens/                      // TODO: scanner, tender_detail, boq, conflicts
test/
  sync_engine_test.dart         // backoff, detection, queue, resolution, round-trips
```

### Sync engine at a glance

Conflict handling is **per field**, not per record (§4 of the design doc):

| Class | Rule | Examples |
|---|---|---|
| A Commercial | **human decides** — never auto-resolved | `unit_price`, `quantity`, `bid_decision`, `status` |
| B Append-only | union merge, both survive | notes, scanned pages, documents |
| C Device-local | client wins | `is_starred`, `last_viewed_at` |
| D Server-authoritative | server wins | `ocr_status`, `risk_score`, `version` |

Unknown fields fail safe to class A. Retries use exponential backoff with full jitter
(2s → 15min, 8 attempts); being offline never consumes an attempt.

`BatchSyncTransport` is a **DEVELOPMENT PROVIDER** — it targets `/api/v1/sync/*`, which is
not yet built on the backend. The default `RestTransport` drives the per-resource endpoints
that already exist.

## Run
```bash
flutter pub get
flutter test          # sync engine tests
flutter run
# Build APK:
flutter build apk --release
```

Backend is FastAPI at /api/v1 — same auth, uses Dio with interceptor for JWT + offline queue.

Scanner pipeline (mock until Tesseract mobile): Capture → Edge Detection → Perspective Correction → Deskew → Blur Detection → Shadow Removal → Page Numbering → Batch → Duplicate Check → Queue for OCR worker.

Phase 8 — scaffold ready for you to finish in VS Code with Android Studio.
