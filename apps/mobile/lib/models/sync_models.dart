/// Offline Sync Engine — data models (§47)
///
/// See `docs/offline-sync.md` for the full design.
///
/// These models are serialised to plain JSON maps rather than generated Hive
/// TypeAdapters. Hive stores `Map<String, dynamic>` natively, so this keeps the
/// scaffold buildable without a `build_runner` step while remaining schema
/// compatible with a later codegen migration.
library;

/// Lifecycle of a single queued operation.
enum SyncOpStatus { pending, inFlight, conflicted, failed, done }

/// Lifecycle of a locally held entity.
enum SyncState { synced, pending, inFlight, conflicted, failed }

/// Global engine phase, surfaced to the UI.
enum SyncPhase { idle, offline, pulling, pushing, conflicted, error }

/// The kind of mutation an operation carries.
enum SyncOp { create, update, delete, upload }

/// Result the server reports for one pushed operation.
enum PushStatus { applied, merged, duplicate, conflict, rejected }

/// Field conflict-resolution class — see §4 of the design doc.
///
/// * [commercial]        — money / go-no-go. Always escalated to a human.
/// * [appendOnly]        — additive data. Union merged, never conflicts.
/// * [deviceLocal]       — presentational. Client wins.
/// * [serverAuthoritative] — computed server-side. Server wins.
enum FieldClass { commercial, appendOnly, deviceLocal, serverAuthoritative }

T _enumFromName<T extends Enum>(List<T> values, String? name, T fallback) {
  if (name == null) return fallback;
  for (final v in values) {
    if (v.name == name) return v;
  }
  return fallback;
}

DateTime? _dateFrom(Object? raw) {
  if (raw == null) return null;
  if (raw is DateTime) return raw.toUtc();
  return DateTime.tryParse(raw.toString())?.toUtc();
}

/// A durable, retryable unit of work in the offline queue.
class SyncOperation {
  SyncOperation({
    required this.operationId,
    required this.entityType,
    required this.localId,
    required this.op,
    required this.payload,
    required this.createdAt,
    this.serverId,
    this.baseVersion = 0,
    this.baseUpdatedAt,
    this.localLamport = 0,
    this.dependsOnLocalId,
    this.attempts = 0,
    this.nextAttemptAt,
    this.lastError,
    this.status = SyncOpStatus.pending,
  });

  /// Idempotency key. The server dedupes on this, making retries safe.
  final String operationId;
  final String entityType;
  final String localId;
  String? serverId;
  final SyncOp op;

  /// Dirty fields only — enables server-side field-level merging.
  final Map<String, dynamic> payload;

  /// Server version this mutation was branched from. `0` for a create.
  final int baseVersion;

  /// Carried for operator display and audit only — never used to order writes.
  final DateTime? baseUpdatedAt;

  /// Device logical clock at enqueue time. Ordering survives a wrong wall clock.
  final int localLamport;

  /// Parent that must obtain a `serverId` before this operation can be pushed.
  final String? dependsOnLocalId;

  final DateTime createdAt;

  /// Only incremented for server-attributable failures; being offline is free.
  int attempts;
  DateTime? nextAttemptAt;
  String? lastError;
  SyncOpStatus status;

  /// FIFO-sortable Hive key. Hive is key-value, so ordering lives in the key.
  String get queueKey =>
      '${createdAt.toUtc().microsecondsSinceEpoch.toString().padLeft(19, '0')}:$operationId';

  bool get isTerminal =>
      status == SyncOpStatus.done || status == SyncOpStatus.failed;

  bool isReady(DateTime now) {
    if (status != SyncOpStatus.pending) return false;
    final gate = nextAttemptAt;
    return gate == null || !gate.isAfter(now);
  }

  Map<String, dynamic> toJson() => {
        'operationId': operationId,
        'entityType': entityType,
        'localId': localId,
        'serverId': serverId,
        'op': op.name,
        'payload': payload,
        'baseVersion': baseVersion,
        'baseUpdatedAt': baseUpdatedAt?.toIso8601String(),
        'localLamport': localLamport,
        'dependsOnLocalId': dependsOnLocalId,
        'createdAt': createdAt.toIso8601String(),
        'attempts': attempts,
        'nextAttemptAt': nextAttemptAt?.toIso8601String(),
        'lastError': lastError,
        'status': status.name,
      };

  factory SyncOperation.fromJson(Map<dynamic, dynamic> json) => SyncOperation(
        operationId: json['operationId'] as String,
        entityType: json['entityType'] as String,
        localId: json['localId'] as String,
        serverId: json['serverId'] as String?,
        op: _enumFromName(SyncOp.values, json['op'] as String?, SyncOp.update),
        payload: Map<String, dynamic>.from(
            (json['payload'] as Map?) ?? const <String, dynamic>{}),
        baseVersion: (json['baseVersion'] as num?)?.toInt() ?? 0,
        baseUpdatedAt: _dateFrom(json['baseUpdatedAt']),
        localLamport: (json['localLamport'] as num?)?.toInt() ?? 0,
        dependsOnLocalId: json['dependsOnLocalId'] as String?,
        createdAt: _dateFrom(json['createdAt']) ?? DateTime.now().toUtc(),
        attempts: (json['attempts'] as num?)?.toInt() ?? 0,
        nextAttemptAt: _dateFrom(json['nextAttemptAt']),
        lastError: json['lastError'] as String?,
        status: _enumFromName(
            SyncOpStatus.values, json['status'] as String?, SyncOpStatus.pending),
      );
}

/// A locally held record. The UI reads only these, so it renders identically
/// online and offline.
class LocalEntity {
  LocalEntity({
    required this.entityType,
    required this.localId,
    required this.data,
    this.serverId,
    this.baseVersion = 0,
    this.baseUpdatedAt,
    this.localLamport = 0,
    Set<String>? dirtyFields,
    this.syncState = SyncState.synced,
  }) : dirtyFields = dirtyFields ?? <String>{};

  final String entityType;

  /// Primary key. Client generated and stable forever, so offline creates are
  /// first-class and can be referenced by children before they reach a server.
  final String localId;
  String? serverId;
  Map<String, dynamic> data;
  int baseVersion;
  DateTime? baseUpdatedAt;
  int localLamport;
  Set<String> dirtyFields;
  SyncState syncState;

  String get storeKey => '$entityType:$localId';

  static String keyFor(String entityType, String localId) =>
      '$entityType:$localId';

  /// Payload for a push — dirty fields only.
  Map<String, dynamic> dirtyPayload() => {
        for (final f in dirtyFields)
          if (data.containsKey(f)) f: data[f],
      };

  Map<String, dynamic> toJson() => {
        'entityType': entityType,
        'localId': localId,
        'serverId': serverId,
        'data': data,
        'baseVersion': baseVersion,
        'baseUpdatedAt': baseUpdatedAt?.toIso8601String(),
        'localLamport': localLamport,
        'dirtyFields': dirtyFields.toList(),
        'syncState': syncState.name,
      };

  factory LocalEntity.fromJson(Map<dynamic, dynamic> json) => LocalEntity(
        entityType: json['entityType'] as String,
        localId: json['localId'] as String,
        serverId: json['serverId'] as String?,
        data: Map<String, dynamic>.from(
            (json['data'] as Map?) ?? const <String, dynamic>{}),
        baseVersion: (json['baseVersion'] as num?)?.toInt() ?? 0,
        baseUpdatedAt: _dateFrom(json['baseUpdatedAt']),
        localLamport: (json['localLamport'] as num?)?.toInt() ?? 0,
        dirtyFields: ((json['dirtyFields'] as List?) ?? const [])
            .map((e) => e.toString())
            .toSet(),
        syncState: _enumFromName(
            SyncState.values, json['syncState'] as String?, SyncState.synced),
      );
}

/// An unresolved divergence on a single field. Only a human closes these.
class SyncConflict {
  SyncConflict({
    required this.conflictId,
    required this.entityType,
    required this.localId,
    required this.field,
    required this.localValue,
    required this.serverValue,
    required this.detectedAt,
    this.serverId,
    this.fieldClass = FieldClass.commercial,
    this.baseVersion = 0,
    this.serverVersion = 0,
    this.localLamport = 0,
    this.localUpdatedAt,
    this.serverUpdatedAt,
    this.serverLastWriter,
    this.resolution = 'PENDING',
    this.resolvedValue,
    this.resolvedAt,
    this.resolvedBy,
    this.reason,
  });

  final String conflictId;
  final String entityType;
  final String localId;
  final String? serverId;
  final String field;
  final dynamic localValue;
  final dynamic serverValue;
  final FieldClass fieldClass;
  final int baseVersion;
  final int serverVersion;
  final int localLamport;
  final DateTime? localUpdatedAt;
  final DateTime? serverUpdatedAt;
  final String? serverLastWriter;
  final DateTime detectedAt;

  /// PENDING | KEEP_LOCAL | KEEP_SERVER | MANUAL
  String resolution;
  dynamic resolvedValue;
  DateTime? resolvedAt;
  String? resolvedBy;
  String? reason;

  bool get isPending => resolution == 'PENDING';

  Map<String, dynamic> toJson() => {
        'conflictId': conflictId,
        'entityType': entityType,
        'localId': localId,
        'serverId': serverId,
        'field': field,
        'localValue': localValue,
        'serverValue': serverValue,
        'fieldClass': fieldClass.name,
        'baseVersion': baseVersion,
        'serverVersion': serverVersion,
        'localLamport': localLamport,
        'localUpdatedAt': localUpdatedAt?.toIso8601String(),
        'serverUpdatedAt': serverUpdatedAt?.toIso8601String(),
        'serverLastWriter': serverLastWriter,
        'detectedAt': detectedAt.toIso8601String(),
        'resolution': resolution,
        'resolvedValue': resolvedValue,
        'resolvedAt': resolvedAt?.toIso8601String(),
        'resolvedBy': resolvedBy,
        'reason': reason,
      };

  factory SyncConflict.fromJson(Map<dynamic, dynamic> json) => SyncConflict(
        conflictId: json['conflictId'] as String,
        entityType: json['entityType'] as String,
        localId: json['localId'] as String,
        serverId: json['serverId'] as String?,
        field: json['field'] as String,
        localValue: json['localValue'],
        serverValue: json['serverValue'],
        fieldClass: _enumFromName(FieldClass.values,
            json['fieldClass'] as String?, FieldClass.commercial),
        baseVersion: (json['baseVersion'] as num?)?.toInt() ?? 0,
        serverVersion: (json['serverVersion'] as num?)?.toInt() ?? 0,
        localLamport: (json['localLamport'] as num?)?.toInt() ?? 0,
        localUpdatedAt: _dateFrom(json['localUpdatedAt']),
        serverUpdatedAt: _dateFrom(json['serverUpdatedAt']),
        serverLastWriter: json['serverLastWriter'] as String?,
        detectedAt: _dateFrom(json['detectedAt']) ?? DateTime.now().toUtc(),
        resolution: json['resolution'] as String? ?? 'PENDING',
        resolvedValue: json['resolvedValue'],
        resolvedAt: _dateFrom(json['resolvedAt']),
        resolvedBy: json['resolvedBy'] as String?,
        reason: json['reason'] as String?,
      );
}

/// Singleton engine state persisted across app restarts.
class SyncMeta {
  SyncMeta({
    required this.deviceId,
    this.cursor,
    this.lamport = 0,
    this.lastPullAt,
    this.lastPushAt,
    this.lastSuccessAt,
    Map<String, String>? idAliases,
    this.phase = SyncPhase.idle,
  }) : idAliases = idAliases ?? <String, String>{};

  final String deviceId;

  /// Opaque pull cursor. Treated as a token — never parsed client-side.
  String? cursor;

  /// Device logical clock, incremented on every local mutation.
  int lamport;
  DateTime? lastPullAt;
  DateTime? lastPushAt;
  DateTime? lastSuccessAt;

  /// `localId -> serverId`, used to rewrite foreign keys at push time.
  final Map<String, String> idAliases;
  SyncPhase phase;

  Map<String, dynamic> toJson() => {
        'deviceId': deviceId,
        'cursor': cursor,
        'lamport': lamport,
        'lastPullAt': lastPullAt?.toIso8601String(),
        'lastPushAt': lastPushAt?.toIso8601String(),
        'lastSuccessAt': lastSuccessAt?.toIso8601String(),
        'idAliases': idAliases,
        'phase': phase.name,
      };

  factory SyncMeta.fromJson(Map<dynamic, dynamic> json) => SyncMeta(
        deviceId: json['deviceId'] as String,
        cursor: json['cursor'] as String?,
        lamport: (json['lamport'] as num?)?.toInt() ?? 0,
        lastPullAt: _dateFrom(json['lastPullAt']),
        lastPushAt: _dateFrom(json['lastPushAt']),
        lastSuccessAt: _dateFrom(json['lastSuccessAt']),
        idAliases: Map<String, String>.from(
            (json['idAliases'] as Map?) ?? const <String, String>{}),
        phase:
            _enumFromName(SyncPhase.values, json['phase'] as String?, SyncPhase.idle),
      );
}

/// One record returned by `GET /api/v1/sync/pull`.
class RemoteChange {
  const RemoteChange({
    required this.entityType,
    required this.serverId,
    required this.version,
    required this.data,
    this.updatedAt,
    this.lastWriter,
    this.deleted = false,
  });

  final String entityType;
  final String serverId;
  final int version;
  final Map<String, dynamic> data;
  final DateTime? updatedAt;
  final String? lastWriter;
  final bool deleted;

  factory RemoteChange.fromJson(Map<dynamic, dynamic> json) => RemoteChange(
        entityType: json['entity_type'] as String,
        serverId: json['server_id'] as String,
        version: (json['version'] as num?)?.toInt() ?? 0,
        data: Map<String, dynamic>.from(
            (json['data'] as Map?) ?? const <String, dynamic>{}),
        updatedAt: _dateFrom(json['updated_at']),
        lastWriter: json['last_writer'] as String?,
        deleted: json['deleted'] as bool? ?? false,
      );
}

/// Response envelope for a pull page.
class PullResult {
  const PullResult({
    required this.changes,
    this.cursor,
    this.hasMore = false,
    this.serverTime,
  });

  final List<RemoteChange> changes;
  final String? cursor;
  final bool hasMore;
  final DateTime? serverTime;

  factory PullResult.fromJson(Map<dynamic, dynamic> json) => PullResult(
        changes: ((json['changes'] as List?) ?? const [])
            .map((e) => RemoteChange.fromJson(e as Map))
            .toList(),
        cursor: json['cursor'] as String?,
        hasMore: json['has_more'] as bool? ?? false,
        serverTime: _dateFrom(json['server_time']),
      );
}

/// Per-operation outcome from `POST /api/v1/sync/push`.
///
/// A push may be *partially* applied: append-only and device-local fields land
/// while commercial fields bounce into [conflictedFields]. Callers must not
/// assume all-or-nothing.
class PushResult {
  const PushResult({
    required this.operationId,
    required this.status,
    this.serverId,
    this.version = 0,
    this.appliedFields = const <String>[],
    this.conflictedFields = const <String>[],
    this.conflictId,
    this.serverState = const <String, dynamic>{},
    this.serverUpdatedAt,
    this.serverLastWriter,
    this.reason,
  });

  final String operationId;
  final PushStatus status;
  final String? serverId;
  final int version;
  final List<String> appliedFields;
  final List<String> conflictedFields;
  final String? conflictId;
  final Map<String, dynamic> serverState;
  final DateTime? serverUpdatedAt;
  final String? serverLastWriter;
  final String? reason;

  factory PushResult.fromJson(Map<dynamic, dynamic> json) {
    final raw = (json['status'] as String? ?? 'APPLIED').toUpperCase();
    const mapping = <String, PushStatus>{
      'APPLIED': PushStatus.applied,
      'MERGED': PushStatus.merged,
      'DUPLICATE': PushStatus.duplicate,
      'CONFLICT': PushStatus.conflict,
      'REJECTED': PushStatus.rejected,
    };
    final serverState = Map<String, dynamic>.from(
        (json['server_state'] as Map?) ?? const <String, dynamic>{});
    return PushResult(
      operationId: json['operation_id'] as String,
      status: mapping[raw] ?? PushStatus.rejected,
      serverId: json['server_id'] as String?,
      version: (json['version'] as num?)?.toInt() ?? 0,
      appliedFields: ((json['applied_fields'] as List?) ?? const [])
          .map((e) => e.toString())
          .toList(),
      conflictedFields: ((json['conflicted_fields'] as List?) ?? const [])
          .map((e) => e.toString())
          .toList(),
      conflictId: json['conflict_id'] as String?,
      serverState: serverState,
      serverUpdatedAt: _dateFrom(serverState['updated_at']),
      serverLastWriter: serverState['last_writer'] as String?,
      reason: json['reason'] as String?,
    );
  }
}

/// Immutable snapshot broadcast on `SyncService.statusStream`.
class SyncStatusSnapshot {
  const SyncStatusSnapshot({
    required this.phase,
    required this.pendingCount,
    required this.inFlightCount,
    required this.conflictCount,
    required this.failedCount,
    this.lastSuccessAt,
    this.nextAttemptAt,
    this.message,
  });

  final SyncPhase phase;
  final int pendingCount;
  final int inFlightCount;
  final int conflictCount;
  final int failedCount;
  final DateTime? lastSuccessAt;
  final DateTime? nextAttemptAt;
  final String? message;

  bool get isClean =>
      pendingCount == 0 &&
      inFlightCount == 0 &&
      conflictCount == 0 &&
      failedCount == 0;

  /// Compact label for the dashboard header.
  String get label {
    if (conflictCount > 0) {
      return '$conflictCount conflict${conflictCount == 1 ? '' : 's'} — review required';
    }
    if (failedCount > 0) return '$failedCount failed';
    switch (phase) {
      case SyncPhase.offline:
        return 'Offline • $pendingCount queued';
      case SyncPhase.pulling:
        return 'Syncing — downloading';
      case SyncPhase.pushing:
        return 'Syncing — uploading $inFlightCount';
      case SyncPhase.error:
        return message ?? 'Sync error';
      case SyncPhase.conflicted:
        return 'Conflicts pending';
      case SyncPhase.idle:
        return pendingCount == 0 ? 'Synced' : '$pendingCount queued';
    }
  }
}
