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

## Structure
```
lib/
  main.dart
  screens/
    dashboard.dart
    scanner.dart  // camera + edge detection + perspective correction
    tender_detail.dart
    boq.dart
    suppliers.dart
  services/
    sync_engine.dart
    offline_db.dart (Hive)
    api.dart (Dio, retries, queue)
```

## Run
```bash
flutter pub get
flutter run
# Build APK:
flutter build apk --release
```

Backend is FastAPI at /api/v1 — same auth, uses Dio with interceptor for JWT + offline queue.

Scanner pipeline (mock until Tesseract mobile): Capture → Edge Detection → Perspective Correction → Deskew → Blur Detection → Shadow Removal → Page Numbering → Batch → Duplicate Check → Queue for OCR worker.

Phase 8 — scaffold ready for you to finish in VS Code with Android Studio.
