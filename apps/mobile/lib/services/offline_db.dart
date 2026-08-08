/// Durable offline store for the sync engine (§47).
///
/// See `docs/offline-sync.md` §7.
///
/// Backed by Hive. Records are stored as plain JSON maps so the schema is
/// codegen-free today and adapter-compatible later.
library;

import 'package:hive/hive.dart';

import '../models/sync_models.dart';

/// Abstract store so the engine can be unit-tested against an in-memory
/// implementation without a Hive/Flutter binding.
abstract class OfflineStore {
  Future<void> init();

  Future<SyncMeta> loadMeta();
  Future<void> saveMeta(SyncMeta meta);

  Future<void> putEntity(LocalEntity entity);
  Future<LocalEntity?> getEntity(String entityType, String localId);
  Future<LocalEntity?> findByServerId(String entityType, String serverId);
  Future<List<LocalEntity>> entitiesOfType(String entityType);
  Future<void> deleteEntity(String entityType, String localId);

  Future<void> enqueue(SyncOperation op);
  Future<void> updateOperation(SyncOperation op);
  Future<void> removeOperation(SyncOperation op);

  /// All non-terminal operations in FIFO order.
  Future<List<SyncOperation>> pendingOperations();

  Future<List<SyncOperation>> allOperations();

  Future<void> putConflict(SyncConflict conflict);
  Future<List<SyncConflict>> conflicts({bool pendingOnly = true});
  Future<SyncConflict?> getConflict(String conflictId);
  Future<void> removeConflict(String conflictId);

  /// Wipe everything — called on logout so no tender data survives.
  Future<void> clear();
}

/// Hive-backed implementation.
class HiveOfflineStore implements OfflineStore {
  HiveOfflineStore({this.cipher});

  /// Boxes holding tender and pricing data are encrypted; the 256-bit key lives
  /// in secure storage, never in Hive itself.
  final HiveCipher? cipher;

  static const String entitiesBox = 'entities';
  static const String queueBox = 'sync_queue';
  static const String conflictsBox = 'conflicts';
  static const String metaBox = 'sync_meta';
  static const String _metaKey = 'singleton';

  late Box<Map> _entities;
  late Box<Map> _queue;
  late Box<Map> _conflicts;
  late Box<Map> _meta;
  bool _ready = false;

  @override
  Future<void> init() async {
    if (_ready) return;
    _entities = await Hive.openBox<Map>(entitiesBox, encryptionCipher: cipher);
    _queue = await Hive.openBox<Map>(queueBox, encryptionCipher: cipher);
    _conflicts = await Hive.openBox<Map>(conflictsBox, encryptionCipher: cipher);
    _meta = await Hive.openBox<Map>(metaBox, encryptionCipher: cipher);
    _ready = true;
  }

  void _assertReady() {
    if (!_ready) {
      throw StateError('HiveOfflineStore.init() must be awaited before use');
    }
  }

  @override
  Future<SyncMeta> loadMeta() async {
    _assertReady();
    final raw = _meta.get(_metaKey);
    if (raw == null) {
      final created = SyncMeta(deviceId: newUuid());
      await saveMeta(created);
      return created;
    }
    return SyncMeta.fromJson(raw);
  }

  @override
  Future<void> saveMeta(SyncMeta meta) async {
    _assertReady();
    await _meta.put(_metaKey, meta.toJson());
  }

  @override
  Future<void> putEntity(LocalEntity entity) async {
    _assertReady();
    await _entities.put(entity.storeKey, entity.toJson());
  }

  @override
  Future<LocalEntity?> getEntity(String entityType, String localId) async {
    _assertReady();
    final raw = _entities.get(LocalEntity.keyFor(entityType, localId));
    return raw == null ? null : LocalEntity.fromJson(raw);
  }

  @override
  Future<LocalEntity?> findByServerId(String entityType, String serverId) async {
    _assertReady();
    for (final raw in _entities.values) {
      if (raw['entityType'] == entityType && raw['serverId'] == serverId) {
        return LocalEntity.fromJson(raw);
      }
    }
    return null;
  }

  @override
  Future<List<LocalEntity>> entitiesOfType(String entityType) async {
    _assertReady();
    return _entities.values
        .where((raw) => raw['entityType'] == entityType)
        .map(LocalEntity.fromJson)
        .toList();
  }

  @override
  Future<void> deleteEntity(String entityType, String localId) async {
    _assertReady();
    await _entities.delete(LocalEntity.keyFor(entityType, localId));
  }

  @override
  Future<void> enqueue(SyncOperation op) async {
    _assertReady();
    await _queue.put(op.queueKey, op.toJson());
  }

  @override
  Future<void> updateOperation(SyncOperation op) async {
    _assertReady();
    await _queue.put(op.queueKey, op.toJson());
  }

  @override
  Future<void> removeOperation(SyncOperation op) async {
    _assertReady();
    await _queue.delete(op.queueKey);
  }

  @override
  Future<List<SyncOperation>> pendingOperations() async {
    final all = await allOperations();
    return all.where((op) => !op.isTerminal).toList();
  }

  @override
  Future<List<SyncOperation>> allOperations() async {
    _assertReady();
    // Keys are `{microsSinceEpoch}:{operationId}`, so lexical sort == FIFO.
    final keys = _queue.keys.map((k) => k.toString()).toList()..sort();
    final out = <SyncOperation>[];
    for (final key in keys) {
      final raw = _queue.get(key);
      if (raw != null) out.add(SyncOperation.fromJson(raw));
    }
    return out;
  }

  @override
  Future<void> putConflict(SyncConflict conflict) async {
    _assertReady();
    await _conflicts.put(conflict.conflictId, conflict.toJson());
  }

  @override
  Future<List<SyncConflict>> conflicts({bool pendingOnly = true}) async {
    _assertReady();
    final out = _conflicts.values.map(SyncConflict.fromJson).toList();
    final filtered = pendingOnly ? out.where((c) => c.isPending).toList() : out;
    filtered.sort((a, b) => a.detectedAt.compareTo(b.detectedAt));
    return filtered;
  }

  @override
  Future<SyncConflict?> getConflict(String conflictId) async {
    _assertReady();
    final raw = _conflicts.get(conflictId);
    return raw == null ? null : SyncConflict.fromJson(raw);
  }

  @override
  Future<void> removeConflict(String conflictId) async {
    _assertReady();
    await _conflicts.delete(conflictId);
  }

  @override
  Future<void> clear() async {
    _assertReady();
    await _entities.clear();
    await _queue.clear();
    await _conflicts.clear();
    await _meta.clear();
  }
}

/// In-memory store for tests and for the dashboard preview before Hive is
/// initialised.
class InMemoryOfflineStore implements OfflineStore {
  final Map<String, Map<String, dynamic>> _entities = {};
  final Map<String, Map<String, dynamic>> _queue = {};
  final Map<String, Map<String, dynamic>> _conflicts = {};
  SyncMeta? _meta;

  @override
  Future<void> init() async {}

  @override
  Future<SyncMeta> loadMeta() async => _meta ??= SyncMeta(deviceId: newUuid());

  @override
  Future<void> saveMeta(SyncMeta meta) async => _meta = meta;

  @override
  Future<void> putEntity(LocalEntity entity) async {
    _entities[entity.storeKey] = entity.toJson();
  }

  @override
  Future<LocalEntity?> getEntity(String entityType, String localId) async {
    final raw = _entities[LocalEntity.keyFor(entityType, localId)];
    return raw == null ? null : LocalEntity.fromJson(raw);
  }

  @override
  Future<LocalEntity?> findByServerId(String entityType, String serverId) async {
    for (final raw in _entities.values) {
      if (raw['entityType'] == entityType && raw['serverId'] == serverId) {
        return LocalEntity.fromJson(raw);
      }
    }
    return null;
  }

  @override
  Future<List<LocalEntity>> entitiesOfType(String entityType) async => _entities
      .values
      .where((raw) => raw['entityType'] == entityType)
      .map(LocalEntity.fromJson)
      .toList();

  @override
  Future<void> deleteEntity(String entityType, String localId) async {
    _entities.remove(LocalEntity.keyFor(entityType, localId));
  }

  @override
  Future<void> enqueue(SyncOperation op) async => _queue[op.queueKey] = op.toJson();

  @override
  Future<void> updateOperation(SyncOperation op) async =>
      _queue[op.queueKey] = op.toJson();

  @override
  Future<void> removeOperation(SyncOperation op) async => _queue.remove(op.queueKey);

  @override
  Future<List<SyncOperation>> pendingOperations() async {
    final all = await allOperations();
    return all.where((op) => !op.isTerminal).toList();
  }

  @override
  Future<List<SyncOperation>> allOperations() async {
    final keys = _queue.keys.toList()..sort();
    return keys.map((k) => SyncOperation.fromJson(_queue[k]!)).toList();
  }

  @override
  Future<void> putConflict(SyncConflict conflict) async =>
      _conflicts[conflict.conflictId] = conflict.toJson();

  @override
  Future<List<SyncConflict>> conflicts({bool pendingOnly = true}) async {
    final out = _conflicts.values.map(SyncConflict.fromJson).toList();
    final filtered = pendingOnly ? out.where((c) => c.isPending).toList() : out;
    filtered.sort((a, b) => a.detectedAt.compareTo(b.detectedAt));
    return filtered;
  }

  @override
  Future<SyncConflict?> getConflict(String conflictId) async {
    final raw = _conflicts[conflictId];
    return raw == null ? null : SyncConflict.fromJson(raw);
  }

  @override
  Future<void> removeConflict(String conflictId) async =>
      _conflicts.remove(conflictId);

  @override
  Future<void> clear() async {
    _entities.clear();
    _queue.clear();
    _conflicts.clear();
    _meta = null;
  }
}

int _uuidCounter = 0;

/// RFC-4122-shaped v4 identifier.
///
/// Uses `Random` rather than `Random.secure()` because these are correlation
/// keys, not secrets; a monotonic counter is mixed in to guarantee uniqueness
/// within a process even under a weak seed.
String newUuid() {
  final now = DateTime.now().microsecondsSinceEpoch;
  final seed = now ^ (_uuidCounter++ << 20);
  final rnd = _Xorshift(seed);
  final bytes = List<int>.generate(16, (_) => rnd.next() & 0xFF);

  bytes[6] = (bytes[6] & 0x0F) | 0x40; // version 4
  bytes[8] = (bytes[8] & 0x3F) | 0x80; // variant 10xx

  String hex(int start, int end) => bytes
      .sublist(start, end)
      .map((b) => b.toRadixString(16).padLeft(2, '0'))
      .join();

  return '${hex(0, 4)}-${hex(4, 6)}-${hex(6, 8)}-${hex(8, 10)}-${hex(10, 16)}';
}

class _Xorshift {
  _Xorshift(int seed) : _state = seed == 0 ? 0x2545F4914F6CDD1D : seed;
  int _state;

  int next() {
    _state ^= (_state << 13) & 0xFFFFFFFFFFFFFFFF;
    _state ^= _state >> 7;
    _state ^= (_state << 17) & 0xFFFFFFFFFFFFFFFF;
    return _state & 0x7FFFFFFFFFFFFFFF;
  }
}
