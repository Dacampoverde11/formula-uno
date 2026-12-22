import 'dart:convert';

import 'package:http/http.dart' as http;

import '../config.dart';
import '../domain/models.dart';

class ApiException implements Exception {
  const ApiException(this.message);
  final String message;
  @override
  String toString() => message;
}

/// Resultado de `POST /sync/batch` ya clasificado para SQLite.
class BatchResult {
  const BatchResult({required this.syncedIds, required this.rejected});

  /// `accepted` + `duplicate`: ambas significan "el servidor ya la tiene".
  final List<String> syncedIds;

  /// id -> motivo del rechazo (p. ej. tiempo por debajo del mínimo).
  final Map<String, String> rejected;
}

class LeaderboardDownload {
  const LeaderboardDownload({required this.changed, required this.serverTime, required this.rows});
  final bool changed;
  final String serverTime;
  final List<LeaderboardRow> rows;
}

/// Cliente HTTP del backend. Solo traduce JSON <-> modelos; no decide nada.
class RaceApiClient {
  RaceApiClient({http.Client? client, String? baseUrl})
      : _client = client ?? http.Client(),
        _base = Uri.parse(baseUrl ?? AppConfig.apiBaseUrl);

  final http.Client _client;
  final Uri _base;

  Future<BatchResult> syncBatch(List<LocalLap> laps) async {
    final response = await _client
        .post(
          _base.replace(path: '/sync/batch'),
          headers: {'content-type': 'application/json'},
          body: jsonEncode({'laps': laps.map((l) => l.toApiJson()).toList()}),
        )
        .timeout(AppConfig.networkTimeout);
    final json = _decode(response);

    final synced = <String>[];
    final rejected = <String, String>{};
    for (final item in (json['results'] as List).cast<Map<String, dynamic>>()) {
      final id = item['id'] as String;
      switch (item['status']) {
        case 'accepted' || 'duplicate':
          synced.add(id);
        case 'rejected':
          rejected[id] = (item['reason'] as String?) ?? 'rechazada por el servidor';
      }
    }
    return BatchResult(syncedIds: synced, rejected: rejected);
  }

  Future<LeaderboardDownload> leaderboard(String trackId, {String? updatedAfter}) async {
    final uri = _base.replace(path: '/leaderboard', queryParameters: {
      'track_id': trackId,
      if (updatedAfter != null) 'updated_after': updatedAfter,
    });
    final json = _decode(await _client.get(uri).timeout(AppConfig.networkTimeout));
    final rows = (json['entries'] as List).cast<Map<String, dynamic>>().map((e) {
      return LeaderboardRow(
        position: e['position'] as int,
        driverId: e['driver_id'] as String,
        driverName: e['driver_name'] as String,
        bestLapMs: e['best_lap_ms'] as int,
        points: e['points'] as int,
        gapMs: e['gap_ms'] as int,
        lapsCount: e['laps_count'] as int,
      );
    }).toList();
    return LeaderboardDownload(
      changed: json['changed'] as bool,
      serverTime: json['server_time'] as String,
      rows: rows,
    );
  }

  Map<String, dynamic> _decode(http.Response response) {
    if (response.statusCode != 200) {
      throw ApiException('HTTP ${response.statusCode}: ${response.body}');
    }
    return jsonDecode(response.body) as Map<String, dynamic>;
  }
}
