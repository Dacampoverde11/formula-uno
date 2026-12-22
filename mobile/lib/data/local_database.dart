import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

/// Base de datos SQLite local. Es la fuente de verdad del DISPOSITIVO:
/// la UI lee y escribe aquí siempre, haya o no red.
class LocalDatabase {
  LocalDatabase._(this.db);
  final Database db;

  static const _fileName = 'formula_uno.db';
  static const _version = 1;

  /// `singleInstance: false` en tests: cada apertura de `:memory:` es una BD nueva y aislada.
  static Future<LocalDatabase> open({
    DatabaseFactory? factory,
    String? path,
    bool singleInstance = true,
  }) async {
    final dbFactory = factory ?? databaseFactory;
    final dbPath = path ?? p.join(await dbFactory.getDatabasesPath(), _fileName);
    final db = await dbFactory.openDatabase(
      dbPath,
      options: OpenDatabaseOptions(
        version: _version,
        onCreate: _createSchema,
        singleInstance: singleInstance,
      ),
    );
    return LocalDatabase._(db);
  }

  static Future<void> _createSchema(Database db, int version) async {
    final batch = db.batch()
      // Vueltas registradas en ESTE dispositivo. sync_status controla la cola de envío.
      ..execute('''
        CREATE TABLE laps (
          id            TEXT PRIMARY KEY,
          driver_id     TEXT NOT NULL,
          driver_name   TEXT NOT NULL,
          track_id      TEXT NOT NULL,
          lap_ms        INTEGER NOT NULL,
          recorded_at   TEXT NOT NULL,
          sync_status   TEXT NOT NULL DEFAULT 'pending'
                        CHECK (sync_status IN ('pending', 'synced', 'rejected')),
          reject_reason TEXT
        )''')
      ..execute('CREATE INDEX idx_laps_status ON laps (sync_status)')
      ..execute('CREATE INDEX idx_laps_track ON laps (track_id)')
      // Última clasificación oficial descargada del servidor, por circuito.
      ..execute('''
        CREATE TABLE leaderboard_cache (
          track_id    TEXT NOT NULL,
          driver_id   TEXT NOT NULL,
          driver_name TEXT NOT NULL,
          position    INTEGER NOT NULL,
          best_lap_ms INTEGER NOT NULL,
          points      INTEGER NOT NULL,
          gap_ms      INTEGER NOT NULL,
          laps_count  INTEGER NOT NULL,
          PRIMARY KEY (track_id, driver_id)
        )''')
      // `server_time` de la última descarga, para pedir solo cambios (updated_after).
      ..execute('''
        CREATE TABLE sync_meta (
          track_id         TEXT PRIMARY KEY,
          last_server_time TEXT NOT NULL
        )''');
    await batch.commit(noResult: true);
  }

  Future<void> close() => db.close();
}
