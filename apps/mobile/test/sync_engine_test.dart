/// Offline Sync Engine tests (§47).
///
/// Run with: `flutter test` (or `dart test`) from `apps/mobile`.
///
/// Coverage matches `docs/offline-sync.md` §10.
library;

import 'dart:math';

import 'package:flutter_test/flutter_test.dart';

import 'package:mts_tenderpro_mobile/models/sync_models.dart';
import 'package:mts_tenderpro_mobile/services/backoff.dart';
import 'package:mts_tenderpro_mobile/services/conflict.dart';
import 'package:mts_tenderpro_mobile/services/offline_db.dart';
import 'package:mts_tenderpro_mobile/services/sync_service.dart';
import 'package:mts_tenderpro_mobile/services/sync_transport.dart';

// ---------------------------------------------------------------------------
// Fakes
// ---------------------------------------------------------------------------

class FakeTransport implements SyncTransport {
  FakeTransport();

  List<RemoteChange> pullChanges = [];
  final List<List<SyncOperation>> pushedBatches = [];

  /// Keyed by operationId; a missing entry defaults to APPLIED.
  Map<String, PushResult> Function(List<SyncOperation>)? responder;
  SyncTransportException? throwOnPush;
  bool online = true;

  @override
  String get name => 'fake';

  @override
  Future<bool> ping() async => online;

  @override
  Future<PullResult> pull({
    String? cursor,
    List<String>? entityTypes,
    int limit = 200,
  }) async {
    final changes = pullChanges;
    pullChanges = [];
    return PullResult(changes: changes, cursor: 'c1', hasMore: false);
  }

  @override
  Future<List<PushResult>> push({
    required String deviceId,
    required List<SyncOperation> operations,
  }) async {
    pushedBatches.add(List.of(operations));
    if (throwOnPush != null) throw throwOnPush!;
    final custom = responder?.call(operations) ?? const <String, PushResult>{};
    return operations
        .map((op) =>
            custom[op.operationId] ??
            PushResult(
              operationId: op.operationId,
              status: PushStatus.applied,
              serverId: op.serverId ?? 'srv-${op.localId}',
              version: op.baseVersion + 1,
              appliedFields: op.payload.keys.toList(),
            ))
        .toList();
  }

  @override
  Future<PushResult> resolveConflict({
    required String conflictId,
    required String resolution,
    Map<String, dynamic>? fieldValues,
    String? reason,
  }) async =>
      PushResult(operationId: conflictId, status: PushStatus.applied);
}

class FakeConnectivity implements ConnectivityProbe {
  FakeConnectivity({this.online = true});
  bool online;

  @override
  Future<bool> get isOnline async => online;

  @override
  Stream<bool>? get onChanged => null;
}

Future<SyncService> buildService(
  FakeTransport transport, {
  FakeConnectivity? connectivity,
  BackoffPolicy? backoff,
}) async {
  final svc = SyncService(
    store: InMemoryOfflineStore(),
    transport: transport,
    connectivity: connectivity ?? FakeConnectivity(),
    backoff: backoff ?? const BackoffPolicy(),
    pollInterval: const Duration(days: 1), // no background ticking in tests
  );
  await svc.start();
  return svc;
}

void main() {
  // -------------------------------------------------------------------------
  group('BackoffPolicy', () {
    const policy = BackoffPolicy();

    test('nominal delay doubles per attempt', () {
      expect(policy.nominalDelay(0), const Duration(seconds: 2));
      expect(policy.nominalDelay(1), const Duration(seconds: 4));
      expect(policy.nominalDelay(2), const Duration(seconds: 8));
      expect(policy.nominalDelay(7), const Duration(seconds: 256));
    });

    test('delay is capped at max and never overflows', () {
      expect(policy.nominalDelay(50), policy.max);
      expect(policy.nominalDelay(1000), policy.max);
    });

    test('jitter stays within 0.5x..1.0x of nominal', () {
      final rng = Random(42);
      for (var attempt = 0; attempt < 8; attempt++) {
        final nominal = policy.nominalDelay(attempt).inMicroseconds;
        for (var i = 0; i < 50; i++) {
          final d = policy.delayFor(attempt, random: rng).inMicroseconds;
          expect(d, greaterThanOrEqualTo((nominal * 0.5).floor()));
          expect(d, lessThanOrEqualTo(nominal));
        }
      }
    });

    test('exhausts at maxAttempts', () {
      expect(policy.isExhausted(7), isFalse);
      expect(policy.isExhausted(8), isTrue);
    });

    test('classifies failures correctly', () {
      expect(policy.classify(statusCode: null), RetryVerdict.hold);
      expect(policy.classify(offline: true, statusCode: 500), RetryVerdict.hold);
      expect(policy.classify(statusCode: 409), RetryVerdict.conflict);
      expect(policy.classify(statusCode: 401), RetryVerdict.reauth);
      expect(policy.classify(statusCode: 403), RetryVerdict.fatal);
      expect(policy.classify(statusCode: 422), RetryVerdict.fatal);
      expect(policy.classify(statusCode: 413), RetryVerdict.fatal);
      for (final code in [408, 425, 429, 500, 502, 503, 504]) {
        expect(policy.classify(statusCode: code), RetryVerdict.retry,
            reason: '$code should retry');
      }
    });

    test('honours numeric Retry-After header', () {
      expect(policy.delayFromHeader('30', 0), const Duration(seconds: 30));
    });

    test('caps Retry-After at max', () {
      expect(policy.delayFromHeader('999999', 0), policy.max);
    });

    test('falls back to backoff for a malformed Retry-After', () {
      final d = policy.delayFromHeader('not-a-date', 2, random: Random(1));
      expect(d, lessThanOrEqualTo(const Duration(seconds: 8)));
    });
  });

  // -------------------------------------------------------------------------
  group('FieldPolicy', () {
    test('classifies each class', () {
      expect(FieldPolicy.classify('unit_price'), FieldClass.commercial);
      expect(FieldPolicy.classify('notes'), FieldClass.appendOnly);
      expect(FieldPolicy.classify('is_starred'), FieldClass.deviceLocal);
      expect(FieldPolicy.classify('ocr_status'), FieldClass.serverAuthoritative);
    });

    test('unknown fields fail safe to commercial', () {
      expect(FieldPolicy.classify('some_new_field'), FieldClass.commercial);
      expect(FieldPolicy.isAutoResolvable('some_new_field'), isFalse);
    });

    test('no commercial field is auto-resolvable', () {
      for (final f in FieldPolicy.commercial) {
        expect(FieldPolicy.isAutoResolvable(f), isFalse, reason: f);
      }
    });

    test('server-authoritative and device-local fields are not pushed', () {
      expect(FieldPolicy.isPushable('ocr_status'), isFalse);
      expect(FieldPolicy.isPushable('is_starred'), isFalse);
      expect(FieldPolicy.isPushable('unit_price'), isTrue);
      expect(FieldPolicy.isPushable('notes'), isTrue);
    });
  });

  // -------------------------------------------------------------------------
  group('ConflictDetector', () {
    const detector = ConflictDetector();

    LocalEntity entity({
      required int baseVersion,
      required Map<String, dynamic> data,
      required Set<String> dirty,
    }) =>
        LocalEntity(
          entityType: 'boq_item',
          localId: 'l1',
          serverId: 's1',
          data: data,
          baseVersion: baseVersion,
          dirtyFields: dirty,
        );

    test('fast-forward when branched from HEAD', () {
      final r = detector.detect(
        local: entity(
            baseVersion: 7, data: {'unit_price': '4200.00'}, dirty: {'unit_price'}),
        serverVersion: 7,
        serverData: {'unit_price': '3000.00'},
      );
      expect(r.outcome, DetectionOutcome.fastForward);
      expect(r.mergeableFields, ['unit_price']);
      expect(r.requiresHuman, isFalse);
    });

    test('field merge when change sets are disjoint', () {
      final r = detector.detect(
        local: entity(
            baseVersion: 7, data: {'unit_price': '4200.00'}, dirty: {'unit_price'}),
        serverVersion: 9,
        serverData: {'description': 'PVC Pipe 110mm'},
      );
      expect(r.outcome, DetectionOutcome.fieldMerge);
      expect(r.mergeableFields, ['unit_price']);
    });

    test('idempotent replay when values already match', () {
      final r = detector.detect(
        local: entity(
            baseVersion: 7, data: {'unit_price': '3850.00'}, dirty: {'unit_price'}),
        serverVersion: 9,
        serverData: {'unit_price': '3850.00'},
      );
      expect(r.outcome, DetectionOutcome.idempotent);
      expect(r.requiresHuman, isFalse);
    });

    test('true conflict on divergent commercial field', () {
      final r = detector.detect(
        local: entity(
            baseVersion: 7, data: {'unit_price': '4200.00'}, dirty: {'unit_price'}),
        serverVersion: 9,
        serverData: {'unit_price': '3850.00'},
      );
      expect(r.outcome, DetectionOutcome.conflict);
      expect(r.conflictingFields, ['unit_price']);
      expect(r.requiresHuman, isTrue);
    });

    test('diverged when local base is ahead of server', () {
      final r = detector.detect(
        local: entity(baseVersion: 12, data: {}, dirty: {}),
        serverVersion: 3,
        serverData: {},
      );
      expect(r.outcome, DetectionOutcome.diverged);
    });

    test('append-only never conflicts even when both sides changed', () {
      final r = detector.detect(
        local: entity(baseVersion: 7, data: {'notes': 'site ok'}, dirty: {'notes'}),
        serverVersion: 9,
        serverData: {'notes': 'need SSC cert'},
      );
      expect(r.requiresHuman, isFalse);
      expect(r.mergeableFields, contains('notes'));
    });

    test('device-local wins, server-authoritative loses', () {
      final r = detector.detect(
        local: entity(
          baseVersion: 7,
          data: {'is_starred': true, 'ocr_status': 'PENDING'},
          dirty: {'is_starred', 'ocr_status'},
        ),
        serverVersion: 9,
        serverData: {'is_starred': false, 'ocr_status': 'DONE'},
      );
      expect(r.clientWinsFields, ['is_starred']);
      expect(r.serverWinsFields, ['ocr_status']);
      expect(r.requiresHuman, isFalse);
    });

    test('the §4 worked example yields exactly one conflict', () {
      final r = detector.detect(
        local: entity(
          baseVersion: 7,
          data: {
            'unit_price': '4200.00',
            'notes': '+site visit ok',
            'is_starred': true,
          },
          dirty: {'unit_price', 'notes', 'is_starred'},
        ),
        serverVersion: 8,
        serverData: {
          'unit_price': '3850.00',
          'notes': '+need SSC cert',
          'is_starred': false,
          'ocr_status': 'DONE',
        },
      );
      expect(r.conflictingFields, ['unit_price']);
      expect(r.mergeableFields, contains('notes'));
      expect(r.clientWinsFields, contains('is_starred'));
    });
  });

  // -------------------------------------------------------------------------
  group('value equality (money as decimal strings)', () {
    test('tolerates decimal string formatting', () {
      expect(ConflictDetector.valuesEqual('3850.00', '3850.0'), isTrue);
      expect(ConflictDetector.valuesEqual('3850.00', 3850), isTrue);
      expect(ConflictDetector.valuesEqual('3850.00', '3850.01'), isFalse);
    });

    test('compares lists and maps deeply', () {
      expect(ConflictDetector.valuesEqual([1, 2], [1, 2]), isTrue);
      expect(ConflictDetector.valuesEqual([1, 2], [2, 1]), isFalse);
      expect(ConflictDetector.valuesEqual({'a': '1.0'}, {'a': 1}), isTrue);
    });

    test('null handling', () {
      expect(ConflictDetector.valuesEqual(null, null), isTrue);
      expect(ConflictDetector.valuesEqual(null, '1'), isFalse);
    });
  });

  group('unionMerge', () {
    test('unions lists without duplicates', () {
      expect(ConflictDetector.unionMerge([1, 2], [2, 3]), [2, 3, 1]);
    });

    test('concatenates distinct strings, keeping both', () {
      final merged = ConflictDetector.unionMerge('local note', 'server note');
      expect(merged, contains('local note'));
      expect(merged, contains('server note'));
    });

    test('does not duplicate a contained string', () {
      expect(ConflictDetector.unionMerge('a\nb', 'a'), 'a\nb');
    });

    test('falls back to keeping both values rather than dropping one', () {
      expect(ConflictDetector.unionMerge(1, 2), [2, 1]);
    });
  });

  // -------------------------------------------------------------------------
  group('SyncService — queue & push', () {
    test('mutate enqueues and push clears dirty state', () async {
      final t = FakeTransport();
      final svc = await buildService(t);

      final id = await svc.createLocal(
          entityType: 'boq_item', data: {'unit_price': '4200.00'});
      expect(svc.status.pendingCount, 1);

      await svc.tick();

      final e = await svc.store.getEntity('boq_item', id);
      expect(e!.syncState, SyncState.synced);
      expect(e.dirtyFields, isEmpty);
      expect(e.serverId, isNotNull);
      expect(svc.status.pendingCount, 0);
    });

    test('server-authoritative and device-local fields are not pushed',
        () async {
      final t = FakeTransport();
      final svc = await buildService(t);

      await svc.createLocal(entityType: 'boq_item', data: {
        'unit_price': '10.00',
        'ocr_status': 'PENDING',
        'is_starred': true,
      });
      await svc.tick();

      final pushed = t.pushedBatches.single.single;
      expect(pushed.payload.keys, ['unit_price']);
    });

    test('offline holds the queue without consuming attempts', () async {
      final t = FakeTransport();
      final conn = FakeConnectivity(online: false);
      final svc = await buildService(t, connectivity: conn);

      await svc.createLocal(entityType: 'boq_item', data: {'unit_price': '1.00'});
      await svc.tick();

      expect(t.pushedBatches, isEmpty);
      expect(svc.status.phase, SyncPhase.offline);

      final ops = await svc.store.allOperations();
      expect(ops.single.attempts, 0);
      expect(ops.single.status, SyncOpStatus.pending);
    });

    test('a 503 schedules a retry and increments attempts', () async {
      final t = FakeTransport()
        ..throwOnPush = SyncTransportException('boom', statusCode: 503);
      final svc = await buildService(t);

      await svc.createLocal(entityType: 'boq_item', data: {'unit_price': '1.00'});
      await svc.tick();

      final op = (await svc.store.allOperations()).single;
      expect(op.attempts, 1);
      expect(op.status, SyncOpStatus.pending);
      expect(op.nextAttemptAt, isNotNull);
    });

    test('a 422 fails permanently and is surfaced, never dropped', () async {
      final t = FakeTransport()
        ..throwOnPush = SyncTransportException('bad', statusCode: 422);
      final svc = await buildService(t);

      final id =
          await svc.createLocal(entityType: 'boq_item', data: {'unit_price': '1'});
      await svc.tick();

      final op = (await svc.store.allOperations()).single;
      expect(op.status, SyncOpStatus.failed);
      expect((await svc.store.getEntity('boq_item', id))!.syncState,
          SyncState.failed);
      expect(svc.status.failedCount, 1);
    });

    test('retries exhaust after maxAttempts', () async {
      final t = FakeTransport()
        ..throwOnPush = SyncTransportException('down', statusCode: 500);
      final svc = await buildService(
        t,
        backoff: const BackoffPolicy(
            base: Duration.zero, max: Duration.zero, maxAttempts: 3),
      );

      await svc.createLocal(entityType: 'boq_item', data: {'unit_price': '1'});
      for (var i = 0; i < 5; i++) {
        await svc.tick();
      }

      expect((await svc.store.allOperations()).single.status,
          SyncOpStatus.failed);
    });

    test('retryFailed re-arms a failed operation', () async {
      final t = FakeTransport()
        ..throwOnPush = SyncTransportException('bad', statusCode: 400);
      final svc = await buildService(t);

      await svc.createLocal(entityType: 'boq_item', data: {'unit_price': '1'});
      await svc.tick();
      expect(svc.status.failedCount, 1);

      t.throwOnPush = null;
      await svc.retryFailed();
      await svc.tick();

      expect(svc.status.failedCount, 0);
      expect(await svc.store.allOperations(), isEmpty);
    });

    test('rejects offline writes that require online approval', () async {
      final svc = await buildService(FakeTransport());

      await expectLater(
        svc.mutate(
            entityType: 'tender', localId: 't1', changes: {'status': 'SUBMITTED'}),
        throwsA(isA<OfflineWriteRejected>()),
      );
      await expectLater(
        svc.mutate(
            entityType: 'company', localId: 'c1', changes: {'name': 'X'}),
        throwsA(isA<OfflineWriteRejected>()),
      );
      await expectLater(
        svc.mutate(
            entityType: 'tender',
            localId: 't1',
            changes: {'banking_details': 'x'}),
        throwsA(isA<OfflineWriteRejected>()),
      );
    });

    test('parent-before-child: child defers until parent has a serverId',
        () async {
      final t = FakeTransport();
      final svc = await buildService(t);

      final parent =
          await svc.createLocal(entityType: 'tender', data: {'title': 'T'});
      await svc.createLocal(
        entityType: 'boq_item',
        data: {'unit_price': '1.00', 'tender_id': parent},
        dependsOnLocalId: parent,
      );

      await svc.tick();

      // First cycle pushes the parent only.
      expect(t.pushedBatches.first.length, 1);
      expect(t.pushedBatches.first.single.entityType, 'tender');

      await svc.tick();

      // Second cycle pushes the child with the foreign key rewritten.
      final child = t.pushedBatches.last.single;
      expect(child.entityType, 'boq_item');
      expect(child.payload['tender_id'], startsWith('srv-'));
    });

    test('a conflicted entity blocks only itself', () async {
      final t = FakeTransport();
      final svc = await buildService(t);

      final a = await svc.createLocal(
          entityType: 'boq_item', data: {'unit_price': '1.00'});
      await svc.createLocal(
          entityType: 'boq_item', data: {'unit_price': '2.00'});

      t.responder = (ops) {
        final target = ops.firstWhere((o) => o.localId == a,
            orElse: () => ops.first);
        return {
          target.operationId: PushResult(
            operationId: target.operationId,
            status: PushStatus.conflict,
            serverId: 'srv-a',
            version: 9,
            conflictedFields: const ['unit_price'],
            serverState: const {'unit_price': '3850.00'},
          ),
        };
      };

      await svc.tick();

      expect((await svc.pendingConflicts()).length, 1);
      expect((await svc.store.getEntity('boq_item', a))!.syncState,
          SyncState.conflicted);
      expect(svc.status.conflictCount, 1);
    });

    test('crash recovery re-arms operations stranded in flight', () async {
      final store = InMemoryOfflineStore();
      await store.enqueue(SyncOperation(
        operationId: 'op1',
        entityType: 'boq_item',
        localId: 'l1',
        op: SyncOp.update,
        payload: const {'unit_price': '1.00'},
        createdAt: DateTime.now().toUtc(),
        status: SyncOpStatus.inFlight,
      ));

      final svc = SyncService(
        store: store,
        transport: FakeTransport(),
        connectivity: FakeConnectivity(online: false),
        pollInterval: const Duration(days: 1),
      );
      await svc.start();

      expect((await store.allOperations()).single.status, SyncOpStatus.pending);
    });
  });

  // -------------------------------------------------------------------------
  group('SyncService — pull reconciliation', () {
    test('adopts unknown server records', () async {
      final t = FakeTransport()
        ..pullChanges = [
          const RemoteChange(
            entityType: 'tender',
            serverId: 's1',
            version: 3,
            data: {'title': 'NamWater PVC'},
          ),
        ];
      final svc = await buildService(t);
      await svc.tick();

      final e = await svc.store.findByServerId('tender', 's1');
      expect(e!.data['title'], 'NamWater PVC');
      expect(e.baseVersion, 3);
      expect(e.syncState, SyncState.synced);
    });

    test('pull raises a conflict for a divergent commercial field', () async {
      final t = FakeTransport();
      final svc = await buildService(t);

      final id = await svc.createLocal(
          entityType: 'boq_item', data: {'unit_price': '4200.00'});
      final entity = (await svc.store.getEntity('boq_item', id))!;
      entity.serverId = 's1';
      entity.baseVersion = 7;
      await svc.store.putEntity(entity);

      t.pullChanges = [
        const RemoteChange(
          entityType: 'boq_item',
          serverId: 's1',
          version: 9,
          data: {'unit_price': '3850.00'},
        ),
      ];
      await svc.tick();

      final conflicts = await svc.pendingConflicts();
      expect(conflicts.length, 1);
      expect(conflicts.single.field, 'unit_price');
      expect(conflicts.single.localValue, '4200.00');
      expect(conflicts.single.serverValue, '3850.00');
      expect(conflicts.single.fieldClass, FieldClass.commercial);
    });

    test('pull union-merges append-only fields, keeping both sides', () async {
      final t = FakeTransport();
      final svc = await buildService(t, connectivity: FakeConnectivity(online: false));

      final id = await svc.createLocal(
          entityType: 'tender', data: {'notes': 'site visit ok'});
      final entity = (await svc.store.getEntity('tender', id))!;
      entity.serverId = 's1';
      entity.baseVersion = 7;
      await svc.store.putEntity(entity);

      t.pullChanges = [
        const RemoteChange(
          entityType: 'tender',
          serverId: 's1',
          version: 9,
          data: {'notes': 'need SSC cert'},
        ),
      ];
      (svc.connectivity as FakeConnectivity).online = true;
      await svc.tick();

      final merged = (await svc.store.getEntity('tender', id))!;
      expect(merged.data['notes'], contains('site visit ok'));
      expect(merged.data['notes'], contains('need SSC cert'));
      expect(await svc.pendingConflicts(), isEmpty);
    });

    test('clean local records simply take server state', () async {
      final t = FakeTransport()
        ..pullChanges = [
          const RemoteChange(
              entityType: 'tender',
              serverId: 's1',
              version: 1,
              data: {'title': 'A'}),
        ];
      final svc = await buildService(t);
      await svc.tick();

      t.pullChanges = [
        const RemoteChange(
            entityType: 'tender',
            serverId: 's1',
            version: 2,
            data: {'title': 'B'}),
      ];
      await svc.tick();

      final e = await svc.store.findByServerId('tender', 's1');
      expect(e!.data['title'], 'B');
      expect(e.baseVersion, 2);
    });
  });

  // -------------------------------------------------------------------------
  group('conflict resolution — human only', () {
    Future<(SyncService, FakeTransport, String)> withConflict() async {
      final t = FakeTransport();
      final svc = await buildService(t);
      final id = await svc.createLocal(
          entityType: 'boq_item', data: {'unit_price': '4200.00'});

      t.responder = (ops) => {
            for (final op in ops)
              op.operationId: PushResult(
                operationId: op.operationId,
                status: PushStatus.conflict,
                serverId: 'srv-1',
                version: 9,
                conflictedFields: const ['unit_price'],
                serverState: const {'unit_price': '3850.00'},
              ),
          };
      await svc.tick();
      t.responder = null;
      return (svc, t, id);
    }

    test('KEEP_SERVER takes the server value and queues nothing', () async {
      final (svc, _, id) = await withConflict();
      final c = (await svc.pendingConflicts()).single;

      await svc.resolveConflict(
        conflictId: c.conflictId,
        resolution: 'KEEP_SERVER',
        resolvedBy: 'admin@tenderpro.local',
        reason: 'office price is current',
      );

      final e = (await svc.store.getEntity('boq_item', id))!;
      expect(e.data['unit_price'], '3850.00');
      expect(e.dirtyFields.contains('unit_price'), isFalse);
      expect(await svc.pendingConflicts(), isEmpty);
    });

    test('KEEP_LOCAL replays at the server version so it fast-forwards',
        () async {
      final (svc, t, id) = await withConflict();
      final c = (await svc.pendingConflicts()).single;

      await svc.resolveConflict(
        conflictId: c.conflictId,
        resolution: 'KEEP_LOCAL',
        resolvedBy: 'admin@tenderpro.local',
      );

      final e = (await svc.store.getEntity('boq_item', id))!;
      expect(e.data['unit_price'], '4200.00');

      await svc.tick();
      final replay = t.pushedBatches.last.single;
      expect(replay.baseVersion, 9);
      expect(replay.payload['unit_price'], '4200.00');
    });

    test('MANUAL applies an operator-entered value', () async {
      final (svc, _, id) = await withConflict();
      final c = (await svc.pendingConflicts()).single;

      await svc.resolveConflict(
        conflictId: c.conflictId,
        resolution: 'MANUAL',
        value: '4050.00',
        resolvedBy: 'admin@tenderpro.local',
        reason: 'confirmed with supplier by phone',
      );

      final e = (await svc.store.getEntity('boq_item', id))!;
      expect(e.data['unit_price'], '4050.00');

      final resolved = (await svc.store.conflicts(pendingOnly: false)).single;
      expect(resolved.resolution, 'MANUAL');
      expect(resolved.resolvedBy, 'admin@tenderpro.local');
      expect(resolved.reason, isNotNull);
    });

    test('MANUAL without a value is rejected', () async {
      final (svc, _, __) = await withConflict();
      final c = (await svc.pendingConflicts()).single;

      await expectLater(
        svc.resolveConflict(
            conflictId: c.conflictId,
            resolution: 'MANUAL',
            resolvedBy: 'admin'),
        throwsA(isA<ArgumentError>()),
      );
    });

    test('an unknown resolution is rejected', () async {
      final (svc, _, __) = await withConflict();
      final c = (await svc.pendingConflicts()).single;

      await expectLater(
        svc.resolveConflict(
            conflictId: c.conflictId, resolution: 'AUTO', resolvedBy: 'admin'),
        throwsA(isA<ArgumentError>()),
      );
    });

    test('resolution unlocks the entity', () async {
      final (svc, _, id) = await withConflict();
      expect((await svc.store.getEntity('boq_item', id))!.syncState,
          SyncState.conflicted);

      final c = (await svc.pendingConflicts()).single;
      await svc.resolveConflict(
        conflictId: c.conflictId,
        resolution: 'KEEP_SERVER',
        resolvedBy: 'admin',
      );

      expect((await svc.store.getEntity('boq_item', id))!.syncState,
          isNot(SyncState.conflicted));
    });
  });

  // -------------------------------------------------------------------------
  group('clock abuse', () {
    test('ordering uses the Lamport clock, not the wall clock', () async {
      final svc = await buildService(FakeTransport(),
          connectivity: FakeConnectivity(online: false));

      final id = await svc.createLocal(
          entityType: 'boq_item', data: {'unit_price': '1.00'});
      final first = (await svc.store.getEntity('boq_item', id))!.localLamport;

      await svc.mutate(
          entityType: 'boq_item',
          localId: id,
          changes: {'unit_price': '2.00'});
      final second = (await svc.store.getEntity('boq_item', id))!.localLamport;

      // Monotonic regardless of what the device clock reports.
      expect(second, greaterThan(first));
    });
  });

  // -------------------------------------------------------------------------
  group('serialisation round-trips', () {
    test('SyncOperation', () {
      final op = SyncOperation(
        operationId: 'op1',
        entityType: 'boq_item',
        localId: 'l1',
        serverId: 's1',
        op: SyncOp.update,
        payload: const {'unit_price': '4200.00'},
        baseVersion: 7,
        localLamport: 3,
        createdAt: DateTime.utc(2026, 8, 8, 9, 13, 58),
        attempts: 2,
      );
      final back = SyncOperation.fromJson(op.toJson());
      expect(back.operationId, op.operationId);
      expect(back.op, SyncOp.update);
      expect(back.payload['unit_price'], '4200.00');
      expect(back.baseVersion, 7);
      expect(back.attempts, 2);
      expect(back.queueKey, op.queueKey);
    });

    test('LocalEntity', () {
      final e = LocalEntity(
        entityType: 'tender',
        localId: 'l1',
        data: const {'title': 'T'},
        dirtyFields: {'title'},
        syncState: SyncState.pending,
      );
      final back = LocalEntity.fromJson(e.toJson());
      expect(back.dirtyFields, {'title'});
      expect(back.syncState, SyncState.pending);
      expect(back.storeKey, 'tender:l1');
    });

    test('SyncConflict', () {
      final c = SyncConflict(
        conflictId: 'c1',
        entityType: 'boq_item',
        localId: 'l1',
        field: 'unit_price',
        localValue: '4200.00',
        serverValue: '3850.00',
        detectedAt: DateTime.utc(2026, 8, 8),
      );
      final back = SyncConflict.fromJson(c.toJson());
      expect(back.field, 'unit_price');
      expect(back.isPending, isTrue);
      expect(back.fieldClass, FieldClass.commercial);
    });

    test('SyncMeta', () {
      final m = SyncMeta(deviceId: 'd1', cursor: 'c', lamport: 5)
        ..idAliases['l1'] = 's1';
      final back = SyncMeta.fromJson(m.toJson());
      expect(back.deviceId, 'd1');
      expect(back.lamport, 5);
      expect(back.idAliases['l1'], 's1');
    });

    test('PushResult parses the §6.2 wire format', () {
      final r = PushResult.fromJson({
        'operation_id': '3b9e',
        'status': 'CONFLICT',
        'server_id': '6f1c',
        'version': 9,
        'applied_fields': <String>[],
        'conflicted_fields': ['unit_price'],
        'conflict_id': 'e41a',
        'server_state': {
          'unit_price': '3850.00',
          'updated_at': '2026-08-08T09:02:11Z',
          'last_writer': 'admin@tenderpro.local',
        },
      });
      expect(r.status, PushStatus.conflict);
      expect(r.conflictedFields, ['unit_price']);
      expect(r.serverLastWriter, 'admin@tenderpro.local');
      expect(r.serverUpdatedAt, isNotNull);
    });

    test('PullResult parses the §6.1 wire format', () {
      final p = PullResult.fromJson({
        'cursor': 'abc',
        'has_more': false,
        'server_time': '2026-08-08T09:14:02Z',
        'changes': [
          {
            'entity_type': 'boq_item',
            'server_id': '6f1c',
            'version': 9,
            'updated_at': '2026-08-08T09:02:11Z',
            'deleted': false,
            'data': {'unit_price': '3850.00'},
          }
        ],
      });
      expect(p.cursor, 'abc');
      expect(p.changes.single.entityType, 'boq_item');
      expect(p.changes.single.version, 9);
    });
  });

  // -------------------------------------------------------------------------
  group('status snapshot', () {
    test('labels reflect the dominant condition', () {
      const clean = SyncStatusSnapshot(
          phase: SyncPhase.idle,
          pendingCount: 0,
          inFlightCount: 0,
          conflictCount: 0,
          failedCount: 0);
      expect(clean.label, 'Synced');
      expect(clean.isClean, isTrue);

      const conflicted = SyncStatusSnapshot(
          phase: SyncPhase.idle,
          pendingCount: 2,
          inFlightCount: 0,
          conflictCount: 1,
          failedCount: 0);
      expect(conflicted.label, contains('1 conflict'));

      const offline = SyncStatusSnapshot(
          phase: SyncPhase.offline,
          pendingCount: 4,
          inFlightCount: 0,
          conflictCount: 0,
          failedCount: 0);
      expect(offline.label, 'Offline • 4 queued');
    });
  });

  // -------------------------------------------------------------------------
  group('newUuid', () {
    test('is v4 shaped and unique', () {
      final seen = <String>{};
      final re = RegExp(
          r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$');
      for (var i = 0; i < 2000; i++) {
        final id = newUuid();
        expect(re.hasMatch(id), isTrue, reason: id);
        expect(seen.add(id), isTrue, reason: 'duplicate $id');
      }
    });
  });
}
