/// Transport abstraction for the offline sync engine (§47, §48).
///
/// See `docs/offline-sync.md` §2.1 and §6.
///
/// Two implementations:
///  * [RestTransport]      — drives the per-resource `/api/v1/*` endpoints that
///                           exist on the FastAPI backend today. This is the
///                           default.
///  * [BatchSyncTransport] — DEVELOPMENT PROVIDER. Targets the `/api/v1/sync/*`
///                           batch contract in §6, which is NOT yet implemented
///                           server-side. It never fabricates success: if the
///                           endpoint is absent the call surfaces a real error.
library;

import 'package:dio/dio.dart';

import '../models/sync_models.dart';

/// Raised when a transport call fails. [statusCode] is null for socket-level
/// failures (no HTTP response at all), which the backoff policy treats as
/// "offline" rather than as a consumed retry attempt.
class SyncTransportException implements Exception {
  SyncTransportException(this.message, {this.statusCode, this.retryAfter});

  final String message;
  final int? statusCode;
  final String? retryAfter;

  bool get isNetworkFailure => statusCode == null;

  @override
  String toString() =>
      'SyncTransportException(${statusCode ?? 'network'}): $message';
}

abstract class SyncTransport {
  /// Human-readable provider name, shown in diagnostics.
  String get name;

  /// Cheap reachability probe.
  Future<bool> ping();

  /// Delta download. [cursor] is opaque and must not be parsed.
  Future<PullResult> pull({String? cursor, List<String>? entityTypes, int limit = 200});

  /// Batch upload. Returns one [PushResult] per operation, in any order —
  /// callers must match on `operationId`.
  Future<List<PushResult>> push({
    required String deviceId,
    required List<SyncOperation> operations,
  });

  /// Resolve a conflict server-side. Only this path may settle a commercial
  /// field, and it always writes an audit entry (§57.6).
  Future<PushResult> resolveConflict({
    required String conflictId,
    required String resolution,
    Map<String, dynamic>? fieldValues,
    String? reason,
  });
}

/// Maps a Dio failure onto a [SyncTransportException].
SyncTransportException _fromDio(DioException e) {
  final response = e.response;
  if (response == null) {
    return SyncTransportException(e.message ?? 'network unreachable');
  }
  final retryAfter = response.headers.value('retry-after');
  return SyncTransportException(
    'HTTP ${response.statusCode}: ${response.statusMessage ?? ''}'.trim(),
    statusCode: response.statusCode,
    retryAfter: retryAfter,
  );
}

/// Drives the real, already-live per-resource REST endpoints.
///
/// The backend has no batch sync route yet, so each operation is mapped onto
/// its natural endpoint. Optimistic concurrency is expressed with an
/// `If-Match: <base_version>` header; when the server does not yet enforce it,
/// divergence is still caught client-side by `ConflictDetector` on the next
/// pull, so no silent overwrite is possible.
class RestTransport implements SyncTransport {
  RestTransport(this.dio);

  final Dio dio;

  @override
  String get name => 'rest';

  /// Entity type -> collection path on `/api/v1`.
  static const Map<String, String> _paths = {
    'tender': '/api/v1/tenders',
    'boq_item': '/api/v1/boq/items',
    'document': '/api/v1/documents',
    'supplier': '/api/v1/suppliers',
    'supplier_quote': '/api/v1/suppliers/quotes',
    'rfq': '/api/v1/rfqs',
    'company': '/api/v1/companies',
  };

  String _pathFor(String entityType) {
    final path = _paths[entityType];
    if (path == null) {
      throw SyncTransportException(
        'no REST route mapped for entity type "$entityType"',
        statusCode: 400,
      );
    }
    return path;
  }

  @override
  Future<bool> ping() async {
    try {
      final res = await dio.get<dynamic>('/health');
      return res.statusCode != null && res.statusCode! < 400;
    } on DioException {
      return false;
    }
  }

  @override
  Future<PullResult> pull({
    String? cursor,
    List<String>? entityTypes,
    int limit = 200,
  }) async {
    final types = entityTypes ?? const ['tender'];
    final changes = <RemoteChange>[];

    for (final type in types) {
      final path = _paths[type];
      if (path == null) continue;
      try {
        final res = await dio.get<dynamic>(
          path,
          queryParameters: {'limit': limit, if (cursor != null) 'since': cursor},
        );
        final body = res.data;
        final items = body is Map
            ? (body['items'] ?? body['results'] ?? body['data'] ?? const [])
            : body;
        if (items is! List) continue;

        for (final item in items) {
          if (item is! Map) continue;
          final id = (item['id'] ?? '').toString();
          if (id.isEmpty) continue;
          changes.add(RemoteChange(
            entityType: type,
            serverId: id,
            version: (item['version'] as num?)?.toInt() ?? 0,
            data: Map<String, dynamic>.from(item),
            updatedAt: DateTime.tryParse((item['updated_at'] ?? '').toString()),
            deleted: item['is_archived'] == true || item['is_active'] == false,
          ));
        }
      } on DioException catch (e) {
        throw _fromDio(e);
      }
    }

    return PullResult(
      changes: changes,
      cursor: DateTime.now().toUtc().toIso8601String(),
      serverTime: DateTime.now().toUtc(),
    );
  }

  @override
  Future<List<PushResult>> push({
    required String deviceId,
    required List<SyncOperation> operations,
  }) async {
    final results = <PushResult>[];
    for (final op in operations) {
      results.add(await _pushOne(deviceId, op));
    }
    return results;
  }

  Future<PushResult> _pushOne(String deviceId, SyncOperation op) async {
    final base = _pathFor(op.entityType);
    final headers = <String, dynamic>{
      'X-Device-Id': deviceId,
      'X-Operation-Id': op.operationId,
      if (op.baseVersion > 0) 'If-Match': '${op.baseVersion}',
    };

    try {
      late final Response<dynamic> res;
      switch (op.op) {
        case SyncOp.create:
          {
            res = await dio.post<dynamic>(base,
                data: op.payload, options: Options(headers: headers));
          }
        case SyncOp.update:
          {
            final id = op.serverId;
            if (id == null) {
              throw SyncTransportException(
                'update requires a serverId (operation ${op.operationId})',
                statusCode: 400,
              );
            }
            res = await dio.put<dynamic>('$base/$id',
                data: op.payload, options: Options(headers: headers));
          }
        case SyncOp.delete:
          {
            final id = op.serverId;
            if (id == null) {
              // Never reached the server, so deleting it is a local no-op.
              return PushResult(
                  operationId: op.operationId, status: PushStatus.duplicate);
            }
            res = await dio.delete<dynamic>('$base/$id',
                options: Options(headers: headers));
          }
        case SyncOp.upload:
          {
            res = await _uploadBlob(op, headers);
          }
      }

      final body = res.data is Map
          ? Map<String, dynamic>.from(res.data as Map)
          : <String, dynamic>{};
      return PushResult(
        operationId: op.operationId,
        status: PushStatus.applied,
        serverId: (body['id'] ?? op.serverId)?.toString(),
        version: (body['version'] as num?)?.toInt() ?? op.baseVersion + 1,
        appliedFields: op.payload.keys.toList(),
        serverState: Map<String, dynamic>.from(body),
      );
    } on DioException catch (e) {
      final mapped = _fromDio(e);
      if (mapped.statusCode == 409) {
        return PushResult(
          operationId: op.operationId,
          status: PushStatus.conflict,
          serverId: op.serverId,
          conflictedFields: op.payload.keys.toList(),
          reason: mapped.message,
        );
      }
      throw mapped;
    }
  }

  Future<Response<dynamic>> _uploadBlob(
      SyncOperation op, Map<String, dynamic> headers) async {
    final filePath = op.payload['file_path']?.toString();
    final parentId = op.payload['parent_server_id']?.toString();
    if (filePath == null || parentId == null) {
      throw SyncTransportException(
        'upload requires file_path and parent_server_id',
        statusCode: 400,
      );
    }
    final form = FormData.fromMap({
      'file': await MultipartFile.fromFile(filePath),
      if (op.payload['sha256'] != null) 'sha256': op.payload['sha256'],
      if (op.payload['page_number'] != null)
        'page_number': op.payload['page_number'],
    });
    return dio.post<dynamic>(
      '/api/v1/tenders/$parentId/documents',
      data: form,
      options: Options(headers: Map<String, dynamic>.from(headers)),
    );
  }

  @override
  Future<PushResult> resolveConflict({
    required String conflictId,
    required String resolution,
    Map<String, dynamic>? fieldValues,
    String? reason,
  }) async {
    // No dedicated conflict route exists on the per-resource API. Resolution is
    // therefore replayed as a normal versioned update by the engine; signalling
    // that explicitly is better than pretending it succeeded here.
    throw SyncTransportException(
      'RestTransport has no conflict endpoint — the engine replays the '
      'resolution as a versioned update instead',
      statusCode: 501,
    );
  }
}

/// DEVELOPMENT PROVIDER — targets the batch contract in `docs/offline-sync.md`
/// §6, which is not yet implemented on the FastAPI backend
/// (`apps/api/app/routers/sync.py` does not exist).
///
/// Calling it against the current server yields a real `404`, which the queue
/// records as a failure. It is wired up so the batch API can be switched on
/// without touching the engine.
class BatchSyncTransport implements SyncTransport {
  BatchSyncTransport(this.dio);

  final Dio dio;

  @override
  String get name => 'batch (DEVELOPMENT PROVIDER — API not yet built)';

  @override
  Future<bool> ping() async {
    try {
      final res = await dio.get<dynamic>('/api/v1/sync/status');
      return res.statusCode != null && res.statusCode! < 400;
    } on DioException {
      return false;
    }
  }

  @override
  Future<PullResult> pull({
    String? cursor,
    List<String>? entityTypes,
    int limit = 200,
  }) async {
    try {
      final res = await dio.get<dynamic>('/api/v1/sync/pull', queryParameters: {
        if (cursor != null) 'cursor': cursor,
        if (entityTypes != null && entityTypes.isNotEmpty)
          'entities': entityTypes.join(','),
        'limit': limit,
      });
      return PullResult.fromJson(Map<dynamic, dynamic>.from(res.data as Map));
    } on DioException catch (e) {
      throw _fromDio(e);
    }
  }

  @override
  Future<List<PushResult>> push({
    required String deviceId,
    required List<SyncOperation> operations,
  }) async {
    try {
      final res = await dio.post<dynamic>('/api/v1/sync/push', data: {
        'device_id': deviceId,
        'client_time': DateTime.now().toUtc().toIso8601String(),
        'operations': operations
            .map((op) => {
                  'operation_id': op.operationId,
                  'entity_type': op.entityType,
                  'local_id': op.localId,
                  'server_id': op.serverId,
                  'op': op.op.name.toUpperCase(),
                  'base_version': op.baseVersion,
                  'base_updated_at': op.baseUpdatedAt?.toIso8601String(),
                  'local_lamport': op.localLamport,
                  'fields': op.payload,
                })
            .toList(),
      });
      final body = Map<dynamic, dynamic>.from(res.data as Map);
      return ((body['results'] as List?) ?? const [])
          .map((r) => PushResult.fromJson(r as Map))
          .toList();
    } on DioException catch (e) {
      throw _fromDio(e);
    }
  }

  @override
  Future<PushResult> resolveConflict({
    required String conflictId,
    required String resolution,
    Map<String, dynamic>? fieldValues,
    String? reason,
  }) async {
    try {
      final res = await dio.post<dynamic>(
        '/api/v1/sync/conflicts/$conflictId/resolve',
        data: {
          'resolution': resolution,
          if (fieldValues != null) 'field_values': fieldValues,
          if (reason != null) 'reason': reason,
        },
      );
      final body = Map<dynamic, dynamic>.from(res.data as Map);
      return PushResult(
        operationId: conflictId,
        status: PushStatus.applied,
        serverId: body['server_id'] as String?,
        version: (body['version'] as num?)?.toInt() ?? 0,
      );
    } on DioException catch (e) {
      throw _fromDio(e);
    }
  }
}
