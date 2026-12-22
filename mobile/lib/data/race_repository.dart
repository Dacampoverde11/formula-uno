import 'package:uuid/uuid.dart';

import '../config.dart';
import '../domain/local_standings.dart';
import '../domain/models.dart';
import 'lap_local_store.dart';
import 'race_api_client.dart';

class SyncReport {
  const SyncReport({this.synced = 0, this.rejected = 0, this.tracksUpdated = 0, this.error});
  final int synced;
  final int rejected;
  final int tracksUpdated;
  final String? error;
  bool get ok => error == null;
}

/// Fachada que usa la UI. Implementa el patrón offline-first:
/// 1. ESCRIBIR siempre primero en SQLite (`pending`), sin esperar a la red.
/// 2. LEER siempre de SQLite.
/// 3. SINCRONIZAR bajo demanda: subir pendientes y bajar cambios.
class RaceRepository {
  RaceRepository({required LapLocalStore store, required RaceApiClient api, Uuid? uuid})
      : _store = store,
        _api = api,
        _uuid = uuid ?? const Uuid();

  final LapLocalStore _store;
  final RaceApiClient _api;
  final Uuid _uuid;

  /// Guarda la vuelta al instante (funciona en modo avión). El UUID se genera
  /// aquí: si el envío se repite, el backend lo reconoce y no la duplica.
  Future<LocalLap> recordLap({
    required Driver driver,
    required Track track,
    required int lapMs,
  }) async {
    final lap = LocalLap(
      id: _uuid.v4(),
      driverId: driver.id,
      driverName: driver.name,
      trackId: track.id,
      lapMs: lapMs,
      recordedAt: DateTime.now().toUtc(),
      syncStatus: SyncStatus.pending,
    );
    await _store.insertLap(lap);
    return lap;
  }

  /// Clasificación local-first: caché oficial + vueltas pendientes (provisional).
  Future<List<LeaderboardRow>> leaderboard(String trackId) async => mergeStandings(
        serverRows: await _store.cachedLeaderboard(trackId),
        localLaps: await _store.lapsForTrack(trackId),
      );

  Future<List<LocalLap>> recentLaps() => _store.recentLaps();

  Future<int> pendingCount() => _store.pendingCount();

  Future<SyncReport> sync() async {
    var synced = 0;
    var rejected = 0;
    try {
      // 1) Subida por lotes. Si la red falla a mitad, lo no confirmado sigue `pending`.
      while (true) {
        final pending = await _store.pendingLaps(limit: AppConfig.syncBatchSize);
        if (pending.isEmpty) break;
        final result = await _api.syncBatch(pending);
        await _store.applySyncResults(syncedIds: result.syncedIds, rejected: result.rejected);
        synced += result.syncedIds.length;
        rejected += result.rejected.length;
        if (result.syncedIds.isEmpty && result.rejected.isEmpty) break; // evita bucles
      }

      // 2) Bajada incremental por circuito con `updated_after`.
      var tracksUpdated = 0;
      for (final track in tracks) {
        final since = await _store.lastServerTime(track.id);
        final download = await _api.leaderboard(track.id, updatedAfter: since);
        if (download.changed) {
          await _store.replaceLeaderboard(
            trackId: track.id,
            rows: download.rows,
            serverTime: download.serverTime,
          );
          tracksUpdated++;
        } else {
          await _store.touchServerTime(track.id, download.serverTime);
        }
      }
      return SyncReport(synced: synced, rejected: rejected, tracksUpdated: tracksUpdated);
    } on Exception catch (error) {
      return SyncReport(
        synced: synced,
        rejected: rejected,
        error: 'Sin conexión con el servidor ($error). Las vueltas siguen guardadas.',
      );
    }
  }
}
