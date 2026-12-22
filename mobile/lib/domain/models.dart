/// Modelos del frontend. La app es "solo frontend": NO es la autoridad de las
/// reglas del juego (eso vive en `backend/src/business`). Aquí solo se modelan
/// los datos que se muestran y se guardan localmente.
library;

enum SyncStatus {
  pending,
  synced,
  rejected;

  static SyncStatus parse(String raw) =>
      SyncStatus.values.firstWhere((s) => s.name == raw, orElse: () => SyncStatus.pending);
}

class Driver {
  const Driver(this.id, this.name);
  final String id;
  final String name;
}

class Track {
  const Track(this.id, this.name, this.lengthKm);
  final String id;
  final String name;
  final double lengthKm;
}

/// Catálogo fijo para la demo (pilotos ficticios).
const drivers = <Driver>[
  Driver('drv-01', 'Alex Rivera'),
  Driver('drv-02', 'Sofía Montes'),
  Driver('drv-03', 'Kenji Ito'),
  Driver('drv-04', 'Lena Vogel'),
  Driver('drv-05', 'Mateo Cruz'),
];

const tracks = <Track>[
  Track('monza', 'Monza', 5.793),
  Track('spa', 'Spa-Francorchamps', 7.004),
  Track('interlagos', 'Interlagos', 4.309),
  Track('suzuka', 'Suzuka', 5.807),
];

class LocalLap {
  const LocalLap({
    required this.id,
    required this.driverId,
    required this.driverName,
    required this.trackId,
    required this.lapMs,
    required this.recordedAt,
    required this.syncStatus,
    this.rejectReason,
  });

  final String id;
  final String driverId;
  final String driverName;
  final String trackId;
  final int lapMs;
  final DateTime recordedAt;
  final SyncStatus syncStatus;
  final String? rejectReason;

  Map<String, Object?> toRow() => {
        'id': id,
        'driver_id': driverId,
        'driver_name': driverName,
        'track_id': trackId,
        'lap_ms': lapMs,
        'recorded_at': recordedAt.toUtc().toIso8601String(),
        'sync_status': syncStatus.name,
        'reject_reason': rejectReason,
      };

  factory LocalLap.fromRow(Map<String, Object?> row) => LocalLap(
        id: row['id']! as String,
        driverId: row['driver_id']! as String,
        driverName: row['driver_name']! as String,
        trackId: row['track_id']! as String,
        lapMs: row['lap_ms']! as int,
        recordedAt: DateTime.parse(row['recorded_at']! as String),
        syncStatus: SyncStatus.parse(row['sync_status']! as String),
        rejectReason: row['reject_reason'] as String?,
      );

  /// Contrato JSON de `POST /laps` y `POST /sync/batch`.
  Map<String, Object?> toApiJson() => {
        'id': id,
        'driver_id': driverId,
        'driver_name': driverName,
        'track_id': trackId,
        'lap_ms': lapMs,
        'recorded_at': recordedAt.toUtc().toIso8601String(),
      };
}

class LeaderboardRow {
  const LeaderboardRow({
    required this.position,
    required this.driverId,
    required this.driverName,
    required this.bestLapMs,
    required this.points,
    required this.gapMs,
    required this.lapsCount,
    this.isProvisional = false,
  });

  final int position;
  final String driverId;
  final String driverName;
  final int bestLapMs;
  final int points;
  final int gapMs;
  final int lapsCount;

  /// `true` si su mejor tiempo viene de una vuelta local aún no confirmada por el servidor.
  final bool isProvisional;
}
