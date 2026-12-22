/// Configuración de la app. La URL del backend se inyecta al compilar:
///   flutter run --dart-define=API_BASE_URL=http://192.168.1.50:8080
/// Por defecto apunta al host desde el emulador de Android (10.0.2.2).
class AppConfig {
  static const apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8080',
  );

  /// Si no hay conexión se falla rápido; la vuelta sigue segura en SQLite como `pending`.
  static const networkTimeout = Duration(seconds: 8);

  /// Debe coincidir con `MAX_BATCH_SIZE` del backend.
  static const syncBatchSize = 500;

  /// 1 s real = 25 s de carrera: una vuelta realista (~80 s) dura ~3 s de pulsación.
  static const simulationSpeed = 25;
}
