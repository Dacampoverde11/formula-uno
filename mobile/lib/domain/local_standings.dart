import 'models.dart';

/// Vista PROVISIONAL de la clasificación mientras no hay red.
///
/// Combina la última clasificación descargada del servidor (caché SQLite) con
/// las vueltas locales aún no confirmadas. No sustituye al backend: al
/// sincronizar, la tabla oficial (con sus puntos) reemplaza a esta. Por eso aquí
/// no se aplican las invariantes (mínimo de 40 s, etc.): eso solo lo decide el
/// servidor; solo se excluyen las vueltas que el servidor YA rechazó.
const _f1Points = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1];

int provisionalPoints(int position) =>
    position >= 1 && position <= _f1Points.length ? _f1Points[position - 1] : 0;

List<LeaderboardRow> mergeStandings({
  required List<LeaderboardRow> serverRows,
  required List<LocalLap> localLaps,
}) {
  final best = <String, _Best>{
    for (final row in serverRows)
      row.driverId: _Best(row.driverName, row.bestLapMs, row.lapsCount, false),
  };

  // Solo las vueltas `pending` aportan algo nuevo: las `synced` ya están en la caché
  // oficial (o lo estarán tras la próxima descarga).
  for (final lap in localLaps.where((l) => l.syncStatus == SyncStatus.pending)) {
    final current = best[lap.driverId];
    if (current == null) {
      best[lap.driverId] = _Best(lap.driverName, lap.lapMs, 1, true);
    } else if (lap.lapMs < current.lapMs) {
      best[lap.driverId] = _Best(lap.driverName, lap.lapMs, current.count + 1, true);
    } else {
      best[lap.driverId] = _Best(current.name, current.lapMs, current.count + 1, current.provisional);
    }
  }

  final ordered = best.entries.toList()
    ..sort((a, b) {
      final byTime = a.value.lapMs.compareTo(b.value.lapMs);
      return byTime != 0 ? byTime : a.key.compareTo(b.key);
    });
  final leaderMs = ordered.isEmpty ? 0 : ordered.first.value.lapMs;

  return [
    for (var i = 0; i < ordered.length; i++)
      LeaderboardRow(
        position: i + 1,
        driverId: ordered[i].key,
        driverName: ordered[i].value.name,
        bestLapMs: ordered[i].value.lapMs,
        points: provisionalPoints(i + 1),
        gapMs: ordered[i].value.lapMs - leaderMs,
        lapsCount: ordered[i].value.count,
        isProvisional: ordered[i].value.provisional,
      ),
  ];
}

class _Best {
  const _Best(this.name, this.lapMs, this.count, this.provisional);
  final String name;
  final int lapMs;
  final int count;
  final bool provisional;
}

/// 81234 -> "1:21.234"
String formatLapTime(int ms) {
  final minutes = ms ~/ 60000;
  final seconds = (ms % 60000) ~/ 1000;
  final millis = ms % 1000;
  return '$minutes:${seconds.toString().padLeft(2, '0')}.${millis.toString().padLeft(3, '0')}';
}

/// Velocidad media en km/h para una vuelta de `lengthKm`.
double averageSpeedKmh(double lengthKm, int lapMs) =>
    lapMs <= 0 ? 0 : lengthKm / (lapMs / 3600000);
