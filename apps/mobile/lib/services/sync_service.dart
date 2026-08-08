/// Offline Sync Engine (§47).
///
/// See `docs/offline-sync.md` for the design. Flow:
///
///   LOCAL DATA -> SYNC QUEUE -> CONFLICT DETECTION -> SERVER -> CONFIRMATION
///
/// Governing rules:
///  * §57.3  never silently resolve conflicts — commercial divergence is always
///           escalated to a human via [SyncConflict].
///  * §57.4  never auto-submit — `READY -> SUBMITTED` is not an offline-eligible
///           transition and is rejected at enqueue time.
///  * §57.7  no LLM arithmetic — money is carried as decimal strings and is
///           never parsed into a double for storage.
library;

import 'dart:async';

import '../models/sync_models.dart';
import 'backoff.dart';
import 'conflict.dart';
import 'offline_db.dart';
import 'sync_transport.dart';

/// Reports whether the device currently has a usable network.
///
/// Kept as an interface so the engine can be tested without
/// `connectivity_plus`, and so a "connected to Wi-Fi but no route to the API"
/// captive-portal case can be modelled by a richer implementation later.
abstract class ConnectivityProbe {
  Future<bool> get isOnline;
  Stream<bool>? get onChanged => null;
}

/// Fallback probe that simply asks the transport.
class TransportConnectivityProbe implements ConnectivityProbe {
  TransportConnectivityProbe(this.transport);
  final SyncTransport transport;

  @override
  Future<bool> get isOnline => transport.ping();

  @override
  Stream<bool>? get onChanged => null;
}

/// Entity types the client is allowed to mutate offline (§1 of the design doc).
const Set<String> kOfflineWritableEntities = {
  'tender',
  'boq_item',
  'document',
  'supplier_quote',
  'note',
  'rfq_draft',
};

/// Tender states that must never be entered from an offline device (§57.4).
const Set<String> kOnlineOnlyTenderStates = {
  'SUBMITTED',
  'AWARDED',
  'LOST',
  'WITHDRAWN',
};

/// Thrown when a mutation is not permitted offline.
class OfflineWriteRejected implements Exception {
  OfflineWriteRejected(this.reason);
  final String reason;
  @override
  String toString() => 'OfflineWriteRejected: $reason';
}

/// The sync engine.
///
/// Single-threaded by construction: [tick] is guarded by [_running] so
/// overlapping triggers (connectivity change + timer + manual pull) collapse
/// into one cycle.
class SyncService {
  SyncService({
    required this.store,
    required this.transport,
    ConnectivityProbe? connectivity,
    this.backoff = const BackoffPolicy(),
    this.detector = const ConflictDetector(),
    this.pollInterval = const Duration(seconds: 90),
    this.batchSize = 25,
    Future<bool> Function()? onReauth,
  })  : connectivity = connectivity ?? TransportConnectivityProbe(transport),
        _onReauth = onReauth;

  final OfflineStore store;
  final SyncTransport transport;
  final ConnectivityProbe connectivity;
  final BackoffPolicy backoff;
  final ConflictDetector detector;
  final Duration pollInterval;
  final int batchSize;

  /// Invoked once when a 401 is seen. Returns true if a fresh token was
  /// obtained. A second 401 for the same operation is fatal.
  final Future<bool> Function()? _onReauth;

  final StreamController<SyncStatusSnapshot> _statusController =
      StreamController<SyncStatusSnapshot>.broadcast();

  /// Live engine status for the dashboard header and per-row badges.
  Stream<SyncStatusSnapshot> get statusStream => _statusController.stream;

  SyncStatusSnapshot _status = const SyncStatusSnapshot(
    phase: SyncPhase.idle,
    pendingCount: 0,
    inFlightCount: 0,
    conflictCount: 0,
    failedCount: 0,
  );

  SyncStatusSnapshot get status => _status;

  late SyncMeta _meta;
  Timer? _timer;
  StreamSubscription<bool>? _connectivitySub;
  bool _running = false;
  bool _started = false;
  bool _reauthAttempted = false;

  /// A sync was requested while a cycle was already running.
  bool _pendingTick = false;

  /// Completes when the current run loop (including any coalesced follow-up)
  /// finishes, so callers of [tick] always await real work.
  Completer<void>? _idle;

  // ---------------------------------------------------------------------
  // Lifecycle
  // ---------------------------------------------------------------------

  Future<void> start() async {
    if (_started) return;
    await store.init();
    _meta = await store.loadMeta();
    _started = true;

    // Crash recovery: an app kill mid-push leaves operations stranded in
    // `inFlight`, where nothing would ever pick them up again. Re-arm them.
    // This is safe because every operation carries an idempotency key, so a
    // replay of one that actually landed returns DUPLICATE.
    for (final op in await store.allOperations()) {
      if (op.status == SyncOpStatus.inFlight) {
        op.status = SyncOpStatus.pending;
        await store.updateOperation(op);
      }
    }

    _timer = Timer.periodic(pollInterval, (_) => unawaited(tick()));
    _connectivitySub = connectivity.onChanged?.listen((online) {
      if (online) unawaited(tick());
    });

    await _publish();
    unawaited(tick());
  }

  Future<void> dispose() async {
    _timer?.cancel();
    await _connectivitySub?.cancel();
    await _statusController.close();
    _started = false;
  }

  /// Purge all local tender data. Called on logout — nothing survives.
  Future<void> signOut() async {
    await store.clear();
    _meta = await store.loadMeta();
    await _publish();
  }

  // ---------------------------------------------------------------------
  // Local mutation API — what the repository layer calls
  // ---------------------------------------------------------------------

  /// Record a local change and queue it for push.
  ///
  /// Writes the shadow record first so the UI updates immediately, then
  /// enqueues a durable [SyncOperation]. Only [FieldPolicy.isPushable] fields
  /// are sent; server-authoritative fields are dropped and device-local fields
  /// stay on the device.
  Future<LocalEntity> mutate({
    required String entityType,
    required String localId,
    required Map<String, dynamic> changes,
    SyncOp op = SyncOp.update,
    String? dependsOnLocalId,
  }) async {
    _assertStarted();
    _guardOfflineWrite(entityType, changes);

    final existing = await store.getEntity(entityType, localId);
    final entity = existing ??
        LocalEntity(
          entityType: entityType,
          localId: localId,
          data: <String, dynamic>{},
        );

    _meta.lamport += 1;
    entity.data = {...entity.data, ...changes};
    entity.localLamport = _meta.lamport;
    entity.dirtyFields = {...entity.dirtyFields, ...changes.keys};

    // Never leave a conflicted entity in a state where a later write looks
    // clean — a pending conflict keeps the entity locked until resolved.
    if (entity.syncState != SyncState.conflicted) {
      entity.syncState = SyncState.pending;
    }

    await store.putEntity(entity);
    await store.saveMeta(_meta);

    final payload = <String, dynamic>{
      for (final e in changes.entries)
        if (FieldPolicy.isPushable(e.key)) e.key: e.value,
    };

    if (payload.isNotEmpty) {
      await store.enqueue(SyncOperation(
        operationId: newUuid(),
        entityType: entityType,
        localId: localId,
        serverId: entity.serverId,
        op: op,
        payload: payload,
        baseVersion: entity.baseVersion,
        baseUpdatedAt: entity.baseUpdatedAt,
        localLamport: entity.localLamport,
        dependsOnLocalId: dependsOnLocalId,
        createdAt: DateTime.now().toUtc(),
      ));
    }

    await _publish();
    return entity;
  }

  /// Create a record offline. Returns the client-generated `localId`, which is
  /// stable forever and may be referenced by children before the record has
  /// ever reached the server.
  Future<String> createLocal({
    required String entityType,
    required Map<String, dynamic> data,
    String? dependsOnLocalId,
  }) async {
    final localId = newUuid();
    await mutate(
      entityType: entityType,
      localId: localId,
      changes: data,
      op: SyncOp.create,
      dependsOnLocalId: dependsOnLocalId,
    );
    return localId;
  }

  /// Queue a captured page / document for upload.
  ///
  /// Uploads are idempotent by SHA-256: the backend dedupes on `hash_sha256`,
  /// so a retry after a partial success returns the existing document rather
  /// than creating a duplicate.
  Future<void> queueUpload({
    required String parentLocalId,
    required String filePath,
    required String sha256,
    int? pageNumber,
  }) async {
    _assertStarted();
    final parent = await store.getEntity('tender', parentLocalId);
    _meta.lamport += 1;

    await store.enqueue(SyncOperation(
      operationId: newUuid(),
      entityType: 'document',
      localId: newUuid(),
      op: SyncOp.upload,
      payload: {
        'file_path': filePath,
        'sha256': sha256,
        'parent_local_id': parentLocalId,
        'parent_server_id': parent?.serverId,
        if (pageNumber != null) 'page_number': pageNumber,
      },
      localLamport: _meta.lamport,
      dependsOnLocalId: parent?.serverId == null ? parentLocalId : null,
      createdAt: DateTime.now().toUtc(),
    ));

    await store.saveMeta(_meta);
    await _publish();
  }

  void _guardOfflineWrite(String entityType, Map<String, dynamic> changes) {
    if (!kOfflineWritableEntities.contains(entityType)) {
      throw OfflineWriteRejected(
        '"$entityType" is not offline-writable — it must be edited online',
      );
    }
    final status = changes['status']?.toString();
    if (entityType == 'tender' && status != null &&
        kOnlineOnlyTenderStates.contains(status)) {
      throw OfflineWriteRejected(
        'transition to $status requires an online human approval (§57.4)',
      );
    }
    for (final field in ['banking_details', 'bank_account', 'mfa_secret']) {
      if (changes.containsKey(field)) {
        throw OfflineWriteRejected('"$field" is never cached or edited offline');
      }
    }
  }

  // ---------------------------------------------------------------------
  // Sync cycle
  // ---------------------------------------------------------------------

  /// Run one full cycle: PULL -> PUSH -> ACK.
  ///
  /// Safe to call concurrently. A call made while a cycle is in flight is
  /// *coalesced*: exactly one more cycle is scheduled after the current one, so
  /// a change enqueued mid-cycle is never stranded until the next poll. The
  /// returned future completes when the engine is idle again.
  Future<void> tick() async {
    if (!_started) return;

    if (_running) {
      _pendingTick = true;
      return _idle?.future ?? Future<void>.value();
    }

    _running = true;
    final idle = _idle = Completer<void>();

    try {
      do {
        _pendingTick = false;
        await _runCycle();
      } while (_pendingTick);
    } finally {
      _running = false;
      _idle = null;
      if (!idle.isCompleted) idle.complete();
    }
  }

  Future<void> _runCycle() async {
    try {
      if (!await connectivity.isOnline) {
        await _publish(phase: SyncPhase.offline);
        return;
      }

      await _pull();
      await _push();

      _meta.lastSuccessAt = DateTime.now().toUtc();
      await store.saveMeta(_meta);
      await _publish();
    } on SyncTransportException catch (e) {
      await _publish(
        phase: e.isNetworkFailure ? SyncPhase.offline : SyncPhase.error,
        message: e.message,
      );
    } catch (e) {
      await _publish(phase: SyncPhase.error, message: e.toString());
    }
  }

  /// PHASE 1 — pull server changes and reconcile into the local store.
  Future<void> _pull() async {
    await _publish(phase: SyncPhase.pulling);

    var cursor = _meta.cursor;
    var guard = 0;

    while (guard++ < 50) {
      final result = await transport.pull(
        cursor: cursor,
        entityTypes: kOfflineWritableEntities.toList(),
      );

      for (final change in result.changes) {
        await _applyRemoteChange(change);
      }

      cursor = result.cursor ?? cursor;
      if (!result.hasMore) break;
    }

    _meta.cursor = cursor;
    _meta.lastPullAt = DateTime.now().toUtc();
    await store.saveMeta(_meta);
  }

  /// Reconcile one remote record against local state.
  ///
  /// A clean local record simply takes the server value. A dirty local record
  /// is run through the detector: server-authoritative fields are overwritten,
  /// append-only fields are union-merged, device-local fields are preserved,
  /// and commercial divergence raises a [SyncConflict].
  Future<void> _applyRemoteChange(RemoteChange change) async {
    var local = await store.findByServerId(change.entityType, change.serverId);

    if (local == null) {
      await store.putEntity(LocalEntity(
        entityType: change.entityType,
        localId: newUuid(),
        serverId: change.serverId,
        data: Map<String, dynamic>.from(change.data),
        baseVersion: change.version,
        baseUpdatedAt: change.updatedAt,
        syncState: SyncState.synced,
      ));
      return;
    }

    if (local.dirtyFields.isEmpty) {
      local.data = Map<String, dynamic>.from(change.data);
      local.baseVersion = change.version;
      local.baseUpdatedAt = change.updatedAt;
      local.syncState = SyncState.synced;
      await store.putEntity(local);
      return;
    }

    final detection = detector.detect(
      local: local,
      serverVersion: change.version,
      serverData: change.data,
    );

    if (detection.outcome == DetectionOutcome.diverged) {
      // Server was restored from a backup (§46): discard the cursor and take
      // server state as the new base, but keep local edits queued.
      _meta.cursor = null;
    }

    final merged = Map<String, dynamic>.from(change.data);

    // Class C — device-local values survive a pull untouched.
    for (final field in detection.clientWinsFields) {
      merged[field] = local.data[field];
    }

    // Class B — union both sides; adding is not overwriting.
    for (final field in detection.mergeableFields) {
      if (FieldPolicy.classify(field) == FieldClass.appendOnly) {
        merged[field] =
            ConflictDetector.unionMerge(local.data[field], change.data[field]);
      } else {
        merged[field] = local.data[field];
      }
    }

    // Class D — server value already present in `merged`; drop the local edit
    // so it is never pushed.
    local.dirtyFields.removeAll(detection.serverWinsFields);

    // Class A divergence — record it and lock the entity.
    for (final field in detection.conflictingFields) {
      merged[field] = change.data[field];
      await _recordConflict(
        entity: local,
        field: field,
        localValue: local.data[field],
        serverValue: change.data[field],
        serverVersion: change.version,
        serverUpdatedAt: change.updatedAt,
        serverLastWriter: change.lastWriter,
      );
    }

    local.data = merged;
    local.baseVersion = change.version;
    local.baseUpdatedAt = change.updatedAt;
    local.syncState = detection.requiresHuman
        ? SyncState.conflicted
        : (local.dirtyFields.isEmpty ? SyncState.synced : SyncState.pending);

    await store.putEntity(local);
  }

  /// PHASE 2 — drain the queue.
  Future<void> _push() async {
    await _publish(phase: SyncPhase.pushing);

    final now = DateTime.now().toUtc();
    final queued = await store.pendingOperations();
    final blockedEntities = <String>{};
    final batch = <SyncOperation>[];

    for (final op in queued) {
      if (batch.length >= batchSize) break;

      final entityKey = LocalEntity.keyFor(op.entityType, op.localId);

      // Per-entity FIFO: a blocked entity holds its own queue but never the
      // global one.
      if (blockedEntities.contains(entityKey)) continue;

      if (!op.isReady(now)) {
        blockedEntities.add(entityKey);
        continue;
      }

      final entity = await store.getEntity(op.entityType, op.localId);
      if (entity?.syncState == SyncState.conflicted) {
        blockedEntities.add(entityKey);
        continue;
      }

      // Parent-before-child: defer, do not fail.
      final parentLocalId = op.dependsOnLocalId;
      if (parentLocalId != null && !_meta.idAliases.containsKey(parentLocalId)) {
        blockedEntities.add(entityKey);
        continue;
      }

      _resolveForeignKeys(op);
      op.status = SyncOpStatus.inFlight;
      await store.updateOperation(op);
      batch.add(op);
      blockedEntities.add(entityKey);
    }

    if (batch.isEmpty) return;

    List<PushResult> results;
    try {
      results = await transport.push(deviceId: _meta.deviceId, operations: batch);
    } on SyncTransportException catch (e) {
      await _handleBatchFailure(batch, e);
      return;
    }

    final byId = {for (final r in results) r.operationId: r};
    for (final op in batch) {
      final result = byId[op.operationId];
      if (result == null) {
        // No verdict returned — requeue rather than assume success.
        op.status = SyncOpStatus.pending;
        op.lastError = 'no result returned for operation';
        await store.updateOperation(op);
        continue;
      }
      await _applyPushResult(op, result);
    }

    _meta.lastPushAt = DateTime.now().toUtc();
    await store.saveMeta(_meta);
  }

  /// Rewrite `localId` foreign keys to their server counterparts once known.
  void _resolveForeignKeys(SyncOperation op) {
    op.serverId ??= _meta.idAliases[op.localId];

    for (final key in ['tender_id', 'supplier_id', 'company_id', 'parent_server_id']) {
      final value = op.payload[key]?.toString();
      if (value == null) continue;
      final alias = _meta.idAliases[value];
      if (alias != null) op.payload[key] = alias;
    }

    final parentLocalId = op.payload['parent_local_id']?.toString();
    if (parentLocalId != null) {
      final alias = _meta.idAliases[parentLocalId];
      if (alias != null) op.payload['parent_server_id'] = alias;
    }
  }

  /// PHASE 3 — apply a per-operation verdict.
  Future<void> _applyPushResult(SyncOperation op, PushResult result) async {
    final entity = await store.getEntity(op.entityType, op.localId);

    switch (result.status) {
      case PushStatus.applied:
      case PushStatus.merged:
      case PushStatus.duplicate:
        {
          _reauthAttempted = false;
          if (result.serverId != null) {
            _meta.idAliases[op.localId] = result.serverId!;
          }
          if (entity != null) {
            entity.serverId = result.serverId ?? entity.serverId;
            entity.baseVersion = result.version;
            entity.baseUpdatedAt =
                result.serverUpdatedAt ?? entity.baseUpdatedAt;

            // Only clear the fields the server confirmed. A field edited again
            // while the request was in flight stays dirty and is pushed next
            // cycle.
            final confirmed = result.appliedFields.isEmpty
                ? op.payload.keys.toSet()
                : result.appliedFields.toSet();
            entity.dirtyFields.removeAll(confirmed);

            if (result.status == PushStatus.merged &&
                result.serverState.isNotEmpty) {
              entity.data = {...entity.data, ...result.serverState};
            }

            entity.syncState = entity.dirtyFields.isEmpty
                ? SyncState.synced
                : SyncState.pending;
            await store.putEntity(entity);
          }
          op.status = SyncOpStatus.done;
          await store.removeOperation(op);
        }

      case PushStatus.conflict:
        {
          op.status = SyncOpStatus.conflicted;
          op.lastError = result.reason ?? 'version conflict';
          await store.updateOperation(op);

          if (entity != null) {
            for (final field in result.conflictedFields) {
              await _recordConflict(
                entity: entity,
                field: field,
                localValue: entity.data[field] ?? op.payload[field],
                serverValue: result.serverState[field],
                serverVersion: result.version,
                serverUpdatedAt: result.serverUpdatedAt,
                serverLastWriter: result.serverLastWriter,
                conflictId: result.conflictId,
              );
            }
            entity.syncState = SyncState.conflicted;
            await store.putEntity(entity);
          }
        }

      case PushStatus.rejected:
        {
          // Never silently drop — surface it.
          op.status = SyncOpStatus.failed;
          op.lastError = result.reason ?? 'rejected by server';
          await store.updateOperation(op);
          if (entity != null) {
            entity.syncState = SyncState.failed;
            await store.putEntity(entity);
          }
        }
    }
  }

  /// Transport-level failure affecting the whole batch.
  Future<void> _handleBatchFailure(
      List<SyncOperation> batch, SyncTransportException e) async {
    final verdict = backoff.classify(
      statusCode: e.statusCode,
      offline: e.isNetworkFailure,
    );

    if (verdict == RetryVerdict.reauth && !_reauthAttempted) {
      _reauthAttempted = true;
      final refreshed = await _onReauth?.call() ?? false;
      for (final op in batch) {
        op.status = SyncOpStatus.pending;
        op.lastError = refreshed ? null : 'authentication required';
        await store.updateOperation(op);
      }
      await _publish(
        phase: refreshed ? SyncPhase.idle : SyncPhase.error,
        message: refreshed ? null : 'Sign in again to continue syncing',
      );
      return;
    }

    for (final op in batch) {
      switch (verdict) {
        case RetryVerdict.hold:
          {
            // Offline: hold the operation without consuming an attempt. Three
            // days in the field must not exhaust the budget.
            op.status = SyncOpStatus.pending;
            op.nextAttemptAt = null;
            op.lastError = e.message;
          }

        case RetryVerdict.retry:
          {
            op.attempts += 1;
            if (backoff.isExhausted(op.attempts)) {
              op.status = SyncOpStatus.failed;
              op.lastError =
                  'gave up after ${op.attempts} attempts: ${e.message}';
              final entity = await store.getEntity(op.entityType, op.localId);
              if (entity != null) {
                entity.syncState = SyncState.failed;
                await store.putEntity(entity);
              }
            } else {
              op.status = SyncOpStatus.pending;
              op.nextAttemptAt = DateTime.now().toUtc().add(
                    backoff.delayFromHeader(e.retryAfter, op.attempts),
                  );
              op.lastError = e.message;
            }
          }

        case RetryVerdict.conflict:
          {
            op.status = SyncOpStatus.conflicted;
            op.lastError = e.message;
          }

        case RetryVerdict.reauth:
        case RetryVerdict.fatal:
          {
            op.status = SyncOpStatus.failed;
            op.lastError = e.message;
            final entity = await store.getEntity(op.entityType, op.localId);
            if (entity != null) {
              entity.syncState = SyncState.failed;
              await store.putEntity(entity);
            }
          }
      }
      await store.updateOperation(op);
    }

    await _publish(
      phase: verdict == RetryVerdict.hold ? SyncPhase.offline : SyncPhase.error,
      message: e.message,
    );
  }

  // ---------------------------------------------------------------------
  // Conflicts — human resolution only
  // ---------------------------------------------------------------------

  Future<void> _recordConflict({
    required LocalEntity entity,
    required String field,
    required dynamic localValue,
    required dynamic serverValue,
    required int serverVersion,
    DateTime? serverUpdatedAt,
    String? serverLastWriter,
    String? conflictId,
  }) async {
    await store.putConflict(SyncConflict(
      conflictId: conflictId ?? newUuid(),
      entityType: entity.entityType,
      localId: entity.localId,
      serverId: entity.serverId,
      field: field,
      localValue: localValue,
      serverValue: serverValue,
      fieldClass: FieldPolicy.classify(field),
      baseVersion: entity.baseVersion,
      serverVersion: serverVersion,
      localLamport: entity.localLamport,
      localUpdatedAt: entity.baseUpdatedAt,
      serverUpdatedAt: serverUpdatedAt,
      serverLastWriter: serverLastWriter,
      detectedAt: DateTime.now().toUtc(),
    ));
  }

  /// Unresolved conflicts, oldest first — drives the Conflicts screen.
  Future<List<SyncConflict>> pendingConflicts() => store.conflicts();

  /// Resolve a conflict. **Only a human may call this** — there is deliberately
  /// no automatic caller anywhere in the engine (§57.3, §57.10).
  ///
  /// [resolution] is `KEEP_LOCAL`, `KEEP_SERVER` or `MANUAL`. `MANUAL` requires
  /// [value]. A reason is recorded for the server-side audit entry.
  Future<void> resolveConflict({
    required String conflictId,
    required String resolution,
    dynamic value,
    required String resolvedBy,
    String? reason,
  }) async {
    _assertStarted();

    final conflict = await store.getConflict(conflictId);
    if (conflict == null) {
      throw StateError('conflict $conflictId not found');
    }
    if (resolution == 'MANUAL' && value == null) {
      throw ArgumentError('MANUAL resolution requires an explicit value');
    }

    final resolved = switch (resolution) {
      'KEEP_LOCAL' => conflict.localValue,
      'KEEP_SERVER' => conflict.serverValue,
      'MANUAL' => value,
      _ => throw ArgumentError('unknown resolution "$resolution"'),
    };

    conflict.resolution = resolution;
    conflict.resolvedValue = resolved;
    conflict.resolvedAt = DateTime.now().toUtc();
    conflict.resolvedBy = resolvedBy;
    conflict.reason = reason;
    await store.putConflict(conflict);

    final entity = await store.getEntity(conflict.entityType, conflict.localId);
    if (entity != null) {
      entity.data[conflict.field] = resolved;

      if (resolution == 'KEEP_SERVER') {
        // Server already holds this value — nothing to push.
        entity.dirtyFields.remove(conflict.field);
      } else {
        entity.dirtyFields.add(conflict.field);
        _meta.lamport += 1;
        entity.localLamport = _meta.lamport;

        // Replay as a fresh operation branched from the *server's* version, so
        // it now fast-forwards.
        await store.enqueue(SyncOperation(
          operationId: newUuid(),
          entityType: entity.entityType,
          localId: entity.localId,
          serverId: entity.serverId,
          op: SyncOp.update,
          payload: {conflict.field: resolved},
          baseVersion: conflict.serverVersion,
          baseUpdatedAt: conflict.serverUpdatedAt,
          localLamport: entity.localLamport,
          createdAt: DateTime.now().toUtc(),
        ));
      }

      // Unlock only once every conflict on this entity is settled.
      final remaining = (await store.conflicts())
          .where((c) => c.localId == entity.localId)
          .isNotEmpty;
      entity.syncState = remaining
          ? SyncState.conflicted
          : (entity.dirtyFields.isEmpty ? SyncState.synced : SyncState.pending);
      await store.putEntity(entity);
    }

    // Drop any queued operation that still carries the pre-resolution value of
    // this field. It was branched from a stale version and would immediately
    // re-conflict; the freshly enqueued operation above supersedes it.
    for (final op in await store.pendingOperations()) {
      if (op.localId != conflict.localId) continue;
      final touchesField = op.payload.containsKey(conflict.field);
      if (op.status == SyncOpStatus.conflicted || touchesField) {
        if (op.baseVersion < conflict.serverVersion) {
          await store.removeOperation(op);
        }
      }
    }

    await store.saveMeta(_meta);
    await _publish();
    unawaited(tick());
  }

  /// Re-arm operations that were parked as `failed` so the operator can retry
  /// by hand after fixing the cause.
  Future<void> retryFailed() async {
    _assertStarted();
    for (final op in await store.allOperations()) {
      if (op.status != SyncOpStatus.failed) continue;
      op.status = SyncOpStatus.pending;
      op.attempts = 0;
      op.nextAttemptAt = null;
      op.lastError = null;
      await store.updateOperation(op);

      final entity = await store.getEntity(op.entityType, op.localId);
      if (entity != null && entity.syncState == SyncState.failed) {
        entity.syncState = SyncState.pending;
        await store.putEntity(entity);
      }
    }
    await _publish();
    unawaited(tick());
  }

  // ---------------------------------------------------------------------
  // Status
  // ---------------------------------------------------------------------

  Future<void> _publish({SyncPhase? phase, String? message}) async {
    final ops = await store.allOperations();
    final conflicts = await store.conflicts();

    final pending =
        ops.where((o) => o.status == SyncOpStatus.pending).length;
    final inFlight =
        ops.where((o) => o.status == SyncOpStatus.inFlight).length;
    final failed = ops.where((o) => o.status == SyncOpStatus.failed).length;

    final nextAttempt = ops
        .map((o) => o.nextAttemptAt)
        .whereType<DateTime>()
        .fold<DateTime?>(null, (a, b) => a == null || b.isBefore(a) ? b : a);

    var resolved = phase ?? SyncPhase.idle;
    if (phase == null && conflicts.isNotEmpty) resolved = SyncPhase.conflicted;

    _meta.phase = resolved;
    _status = SyncStatusSnapshot(
      phase: resolved,
      pendingCount: pending,
      inFlightCount: inFlight,
      conflictCount: conflicts.length,
      failedCount: failed,
      lastSuccessAt: _meta.lastSuccessAt,
      nextAttemptAt: nextAttempt,
      message: message,
    );

    if (!_statusController.isClosed) _statusController.add(_status);
  }

  void _assertStarted() {
    if (!_started) throw StateError('SyncService.start() must be awaited first');
  }
}
