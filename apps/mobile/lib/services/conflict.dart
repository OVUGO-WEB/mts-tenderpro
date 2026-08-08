/// Conflict detection and field-class policy for the offline sync engine (§47).
///
/// See `docs/offline-sync.md` §3 and §4.
///
/// Governing business rule (§57.3): *never silently resolve conflicts*. Any
/// field with commercial meaning that diverges is escalated to a human. No code
/// path in this file may pick a winner for a commercial field, and no LLM is
/// ever consulted (§57.7).
library;

import '../models/sync_models.dart';

/// Outcome of comparing a local branch against server state.
enum DetectionOutcome {
  /// Client branched from HEAD — apply directly.
  fastForward,

  /// Concurrent, but the changed field sets are disjoint — safe field merge.
  fieldMerge,

  /// Same fields, same values — idempotent replay, no write needed.
  idempotent,

  /// Same fields, differing values on a non-auto-resolvable class.
  conflict,

  /// `baseVersion > serverVersion` — impossible unless the server was restored
  /// from a backup (§46). Client must discard its cursor and re-pull.
  diverged,
}

/// Result of a local detection pass.
class DetectionResult {
  const DetectionResult({
    required this.outcome,
    this.mergeableFields = const <String>[],
    this.conflictingFields = const <String>[],
    this.serverWinsFields = const <String>[],
    this.clientWinsFields = const <String>[],
  });

  final DetectionOutcome outcome;

  /// Append-only / disjoint fields that can be pushed as-is.
  final List<String> mergeableFields;

  /// Commercial fields that diverged — must go to a human.
  final List<String> conflictingFields;

  /// Server-authoritative fields — local value discarded.
  final List<String> serverWinsFields;

  /// Device-local fields — client value kept.
  final List<String> clientWinsFields;

  bool get requiresHuman => conflictingFields.isNotEmpty;
}

/// Field-class registry — the heart of the resolution policy.
///
/// Policy is a property of the *field*, not the entity, so a single push can be
/// partially applied: notes merge while a price escalates.
class FieldPolicy {
  const FieldPolicy._();

  /// Class A — money and go/no-go decisions. Always `MANUAL_REVIEW`.
  static const Set<String> commercial = {
    'unit_price',
    'total_price',
    'quantity',
    'vat_included',
    'estimated_value',
    'bid_decision',
    'bid_score',
    'status',
    'margin',
    'markup',
    'margin_percent',
    'landed_cost',
    'freight_cost',
    'duty_cost',
    'currency',
    'quoted_price',
    'lead_time_days',
    'submission_method',
    'closing_date',
    'closing_time',
  };

  /// Class B — additive. Union merged; a conflict is not representable.
  static const Set<String> appendOnly = {
    'notes',
    'annotations',
    'pages',
    'documents',
    'attachments',
    'photos',
    'rfq_drafts',
    'comments',
    'activity',
  };

  /// Class C — presentational, device-scoped. Client wins; losing it costs
  /// nothing.
  static const Set<String> deviceLocal = {
    'is_starred',
    'last_viewed_at',
    'is_read',
    'local_sort',
    'local_filter',
    'draft_text',
    'scroll_position',
  };

  /// Class D — computed server-side. The client cannot be right about these.
  static const Set<String> serverAuthoritative = {
    'id',
    'version',
    'created_at',
    'updated_at',
    'owner_id',
    'ocr_status',
    'ocr_confidence',
    'page_count',
    'hash_sha256',
    'storage_path',
    'risk_score',
    'confidence',
    'evidence',
    'compliance_status',
    'analytics',
    'last_writer',
  };

  /// Classify a field. Unknown fields default to [FieldClass.commercial] —
  /// fail safe: an unrecognised field is escalated rather than auto-merged.
  static FieldClass classify(String field) {
    if (deviceLocal.contains(field)) return FieldClass.deviceLocal;
    if (serverAuthoritative.contains(field)) return FieldClass.serverAuthoritative;
    if (appendOnly.contains(field)) return FieldClass.appendOnly;
    if (commercial.contains(field)) return FieldClass.commercial;
    return FieldClass.commercial;
  }

  /// True when a divergence on this field may be resolved without a human.
  static bool isAutoResolvable(String field) =>
      classify(field) != FieldClass.commercial;

  /// Whether the client is permitted to push this field at all.
  static bool isPushable(String field) {
    final c = classify(field);
    return c != FieldClass.serverAuthoritative && c != FieldClass.deviceLocal;
  }
}

/// Detects divergence using `(serverVersion, deviceId, localLamport)`.
///
/// Wall-clock timestamps are deliberately *not* used to order writes: Android
/// clocks drift and can be edited by hand. Timestamps are carried only so the
/// operator can see "your 14:32 vs office 15:07" when resolving.
class ConflictDetector {
  const ConflictDetector();

  /// Compare a local entity against known server state.
  DetectionResult detect({
    required LocalEntity local,
    required int serverVersion,
    required Map<String, dynamic> serverData,
  }) {
    if (local.baseVersion > serverVersion) {
      return const DetectionResult(outcome: DetectionOutcome.diverged);
    }

    final mergeable = <String>[];
    final conflicting = <String>[];
    final serverWins = <String>[];
    final clientWins = <String>[];

    for (final field in local.dirtyFields) {
      final fieldClass = FieldPolicy.classify(field);

      if (fieldClass == FieldClass.serverAuthoritative) {
        serverWins.add(field);
        continue;
      }
      if (fieldClass == FieldClass.deviceLocal) {
        clientWins.add(field);
        continue;
      }
      if (fieldClass == FieldClass.appendOnly) {
        mergeable.add(field);
        continue;
      }

      // Class A (commercial) from here down.

      // Client branched from HEAD: nobody else touched this record.
      if (local.baseVersion == serverVersion) {
        mergeable.add(field);
        continue;
      }

      // Concurrent edit. Did the server actually touch *this* field?
      if (!serverData.containsKey(field)) {
        // Disjoint change set — safe to merge.
        mergeable.add(field);
        continue;
      }

      if (valuesEqual(local.data[field], serverData[field])) {
        // Idempotent replay — the same value already landed.
        continue;
      }

      conflicting.add(field);
    }

    if (conflicting.isNotEmpty) {
      return DetectionResult(
        outcome: DetectionOutcome.conflict,
        mergeableFields: mergeable,
        conflictingFields: conflicting,
        serverWinsFields: serverWins,
        clientWinsFields: clientWins,
      );
    }

    if (mergeable.isEmpty && clientWins.isEmpty) {
      return DetectionResult(
        outcome: DetectionOutcome.idempotent,
        serverWinsFields: serverWins,
      );
    }

    return DetectionResult(
      outcome: local.baseVersion == serverVersion
          ? DetectionOutcome.fastForward
          : DetectionOutcome.fieldMerge,
      mergeableFields: mergeable,
      serverWinsFields: serverWins,
      clientWinsFields: clientWins,
    );
  }

  /// Value equality that tolerates the JSON round-trip.
  ///
  /// Money arrives as a decimal *string* (never a float — §57.7), so
  /// `"3850.00"` and `"3850.0"` must compare equal without ever being parsed
  /// into a lossy double for storage.
  static bool valuesEqual(dynamic a, dynamic b) {
    if (identical(a, b)) return true;
    if (a == null || b == null) return a == b;
    if (a == b) return true;

    final na = _asNum(a);
    final nb = _asNum(b);
    if (na != null && nb != null) return na == nb;

    if (a is List && b is List) {
      if (a.length != b.length) return false;
      for (var i = 0; i < a.length; i++) {
        if (!valuesEqual(a[i], b[i])) return false;
      }
      return true;
    }

    if (a is Map && b is Map) {
      if (a.length != b.length) return false;
      for (final key in a.keys) {
        if (!b.containsKey(key)) return false;
        if (!valuesEqual(a[key], b[key])) return false;
      }
      return true;
    }

    return false;
  }

  static num? _asNum(dynamic v) {
    if (v is num) return v;
    if (v is String) return num.tryParse(v.trim());
    return null;
  }

  /// Union merge for class B fields. Both sides survive — adding is not
  /// overwriting.
  static dynamic unionMerge(dynamic localValue, dynamic serverValue) {
    if (localValue == null) return serverValue;
    if (serverValue == null) return localValue;

    if (localValue is List && serverValue is List) {
      final out = List<dynamic>.from(serverValue);
      for (final item in localValue) {
        if (!out.any((e) => valuesEqual(e, item))) out.add(item);
      }
      return out;
    }

    if (localValue is Map && serverValue is Map) {
      return {...serverValue, ...localValue};
    }

    if (localValue is String && serverValue is String) {
      if (localValue == serverValue) return serverValue;
      if (localValue.contains(serverValue)) return localValue;
      if (serverValue.contains(localValue)) return serverValue;
      return '$serverValue\n$localValue';
    }

    // Not unionable — keep both visible rather than dropping one.
    return [serverValue, localValue];
  }
}
