import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:formula_uno/data/lap_local_store.dart';
import 'package:formula_uno/data/local_database.dart';
import 'package:formula_uno/data/race_api_client.dart';
import 'package:formula_uno/data/race_repository.dart';
import 'package:formula_uno/domain/local_standings.dart';
import 'package:formula_uno/domain/models.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

LocalLap lap(String driver, int ms, SyncStatus status) => LocalLap(
      id: '$driver-$ms',
      driverId: driver,
      driverName: driver,
      trackId: 'monza',
      lapMs: ms,
      recordedAt: DateTime.utc(2026, 12, 21),
      syncStatus: status,
    );

const serverRow = LeaderboardRow(
  position: 1, driverId: 'a', driverName: 'a', bestLapMs: 80000, points: 25, gapMs: 0, lapsCount: 3,
);

Future<RaceRepository> repoWith(MockClient client) async {
  sqfliteFfiInit();
  final db = await LocalDatabase.open(
    factory: databaseFactoryFfi,
    path: inMemoryDatabasePath,
    singleInstance: false,
  );
  return RaceRepository(
    store: LapLocalStore(db),
    api: RaceApiClient(client: client, baseUrl: 'http://test'),
  );
}

void main() {
  test('formatea tiempos de vuelta', () {
    expect(formatLapTime(81234), '1:21.234');
    expect(formatLapTime(40000), '0:40.000');
  });

  test('una vuelta pendiente más rápida pasa delante y queda provisional', () {
    final rows = mergeStandings(
      serverRows: [serverRow],
      localLaps: [lap('b', 79000, SyncStatus.pending)],
    );
    expect(rows.map((r) => r.driverId), ['b', 'a']);
    expect(rows.first.isProvisional, isTrue);
    expect(rows.map((r) => r.points), [25, 18]);
  });

  test('las vueltas rechazadas no cuentan', () {
    final rows = mergeStandings(
      serverRows: [serverRow],
      localLaps: [lap('b', 10000, SyncStatus.rejected)],
    );
    expect(rows.map((r) => r.driverId), ['a']);
  });

  test('offline: la vuelta se guarda pending y sobrevive a un sync fallido', () async {
    final repo = await repoWith(MockClient((_) async => throw http.ClientException('modo avión')));
    await repo.recordLap(driver: drivers.first, track: tracks.first, lapMs: 81000);

    final report = await repo.sync();

    expect(report.ok, isFalse);
    expect(await repo.pendingCount(), 1);
    expect((await repo.leaderboard('monza')).single.isProvisional, isTrue);
  });

  test('online: accepted -> synced, rejected -> rejected, y baja la clasificación', () async {
    late List<dynamic> sent;
    final repo = await repoWith(MockClient((request) async {
      if (request.url.path == '/sync/batch') {
        sent = (jsonDecode(request.body) as Map)['laps'] as List;
        return http.Response(jsonEncode({
          'results': [
            {'id': sent[0]['id'], 'status': 'accepted', 'reason': null},
            {'id': sent[1]['id'], 'status': 'rejected', 'reason': 'lap_ms demasiado bajo'},
          ],
        }), 200);
      }
      final track = request.url.queryParameters['track_id'];
      return http.Response(jsonEncode({
        'track_id': track,
        'server_time': '2026-12-21T12:00:00Z',
        'changed': track == 'monza',
        'entries': track == 'monza'
            ? [
                {
                  'position': 1, 'driver_id': 'drv-01', 'driver_name': 'Alex Rivera',
                  'best_lap_ms': 81000, 'best_lap_id': sent[0]['id'], 'points': 25,
                  'gap_ms': 0, 'laps_count': 1,
                },
              ]
            : [],
      }), 200);
    }));
    await repo.recordLap(driver: drivers.first, track: tracks.first, lapMs: 81000);
    await repo.recordLap(driver: drivers[1], track: tracks.first, lapMs: 5000);

    final report = await repo.sync();

    expect(report.ok, isTrue);
    expect(report.synced, 1);
    expect(report.rejected, 1);
    expect(await repo.pendingCount(), 0);
    final board = await repo.leaderboard('monza');
    expect(board.single.driverName, 'Alex Rivera');
    expect(board.single.isProvisional, isFalse);
  });
}
