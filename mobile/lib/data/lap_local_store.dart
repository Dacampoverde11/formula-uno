import 'package:sqflite/sqflite.dart';

import '../domain/models.dart';
import 'local_database.dart';

/// Acceso a las tablas locales. Sin red, sin reglas: solo SQLite.
class LapLocalStore {
  LapLocalStore(this._local);
  final LocalDatabase _local;

  Database get _db => _local.db;

  Future<void> insertLap(LocalLap lap) =>
      _db.insert('laps', lap.toRow(), conflictAlgorithm: ConflictAlgorithm.abort);

  Future<List<LocalLap>> pendingLaps({required int limit}) async {
    final rows = await _db.query(
      'laps',
      where: 'sync_status = ?',
      whereArgs: [SyncStatus.pending.name],
      orderBy: 'recorded_at ASC',
      limit: limit,
    );
    return rows.map(LocalLap.fromRow).toList();
  }

  Future<int> pendingCount() async {
    final result = await _db.rawQuery(
      'SELECT COUNT(*) AS n FROM laps WHERE sync_status = ?',
      [SyncStatus.pending.name],
    );
    return (result.first['n'] as int?) ?? 0;
  }

  Future<List<LocalLap>> lapsForTrack(String trackId) async {
    final rows = await _db.query('laps', where: 'track_id = ?', whereArgs: [trackId]);
    return rows.map(LocalLap.fromRow).toList();
  }

  Future<List<LocalLap>> recentLaps({int limit = 20}) async {
    final rows = await _db.query('laps', orderBy: 'recorded_at DESC', limit: limit);
    return rows.map(LocalLap.fromRow).toList();
  }

  /// Aplica el resultado del lote en UNA transacción: o se marcan todas o ninguna.
  Future<void> applySyncResults({
    required List<String> syncedIds,
    required Map<String, String> rejected,
  }) {
    return _db.transaction((txn) async {
      final batch = txn.batch();
      for (final id in syncedIds) {
        batch.update(
          'laps',
          {'sync_status': SyncStatus.synced.name, 'reject_reason': null},
          where: 'id = ?',
          whereArgs: [id],
        );
      }
      rejected.forEach((id, reason) {
        batch.update(
          'laps',
          {'sync_status': SyncStatus.rejected.name, 'reject_reason': reason},
          where: 'id = ?',
          whereArgs: [id],
        );
      });
      await batch.commit(noResult: true);
    });
  }

  Future<List<LeaderboardRow>> cachedLeaderboard(String trackId) async {
    final rows = await _db.query(
      'leaderboard_cache',
      where: 'track_id = ?',
      whereArgs: [trackId],
      orderBy: 'position ASC',
    );
    return rows
        .map((r) => LeaderboardRow(
              position: r['position']! as int,
              driverId: r['driver_id']! as String,
              driverName: r['driver_name']! as String,
              bestLapMs: r['best_lap_ms']! as int,
              points: r['points']! as int,
              gapMs: r['gap_ms']! as int,
              lapsCount: r['laps_count']! as int,
            ))
        .toList();
  }

  /// Reemplaza la clasificación cacheada de un circuito y guarda el `server_time`.
  Future<void> replaceLeaderboard({
    required String trackId,
    required List<LeaderboardRow> rows,
    required String serverTime,
  }) {
    return _db.transaction((txn) async {
      await txn.delete('leaderboard_cache', where: 'track_id = ?', whereArgs: [trackId]);
      final batch = txn.batch();
      for (final r in rows) {
        batch.insert('leaderboard_cache', {
          'track_id': trackId,
          'driver_id': r.driverId,
          'driver_name': r.driverName,
          'position': r.position,
          'best_lap_ms': r.bestLapMs,
          'points': r.points,
          'gap_ms': r.gapMs,
          'laps_count': r.lapsCount,
        });
      }
      await batch.commit(noResult: true);
      await _saveServerTime(txn, trackId, serverTime);
    });
  }

  /// Sin cambios en el servidor: solo se avanza la marca de tiempo.
  Future<void> touchServerTime(String trackId, String serverTime) =>
      _saveServerTime(_db, trackId, serverTime);

  Future<String?> lastServerTime(String trackId) async {
    final rows = await _db.query('sync_meta', where: 'track_id = ?', whereArgs: [trackId]);
    return rows.isEmpty ? null : rows.first['last_server_time'] as String;
  }

  Future<void> _saveServerTime(DatabaseExecutor exec, String trackId, String serverTime) =>
      exec.insert(
        'sync_meta',
        {'track_id': trackId, 'last_server_time': serverTime},
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
}
