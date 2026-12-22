import 'dart:async';

import 'package:flutter/material.dart';

import '../config.dart';
import '../data/race_repository.dart';
import '../domain/local_standings.dart';
import '../domain/models.dart';
import 'widgets/car_viewer.dart';

/// Pantalla de simulación: piloto + circuito + "Iniciar / Registrar vuelta".
class RaceScreen extends StatefulWidget {
  const RaceScreen({super.key, required this.repository});
  final RaceRepository repository;

  @override
  State<RaceScreen> createState() => _RaceScreenState();
}

class _RaceScreenState extends State<RaceScreen> {
  static const _tick = Duration(milliseconds: 50);
  /// Solo un AVISO visual. La regla real (40 000 ms) la aplica el backend.
  static const _serverMinLapMsHint = 40000;

  final _stopwatch = Stopwatch();
  Timer? _ticker;
  Driver _driver = drivers.first;
  Track _track = tracks.first;
  List<LocalLap> _recent = const [];

  bool get _running => _stopwatch.isRunning;
  int get _simulatedMs => _stopwatch.elapsedMilliseconds * AppConfig.simulationSpeed;

  @override
  void initState() {
    super.initState();
    _loadRecent();
  }

  @override
  void dispose() {
    _ticker?.cancel();
    super.dispose();
  }

  Future<void> _loadRecent() async {
    final recent = await widget.repository.recentLaps();
    if (mounted) setState(() => _recent = recent);
  }

  Future<void> _onMainButton() async {
    if (!_running) {
      _stopwatch
        ..reset()
        ..start();
      _ticker = Timer.periodic(_tick, (_) => setState(() {}));
      setState(() {});
      return;
    }
    _stopwatch.stop();
    _ticker?.cancel();
    final lapMs = _simulatedMs;
    // Se guarda en SQLite al instante, con o sin red.
    await widget.repository.recordLap(driver: _driver, track: _track, lapMs: lapMs);
    await _loadRecent();
    if (!mounted) return;
    final warning = lapMs <= _serverMinLapMsHint ? ' · demasiado rápida: el servidor la rechazará' : '';
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Vuelta ${formatLapTime(lapMs)} guardada (pendiente)$warning')),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text('Formula Uno', style: theme.textTheme.headlineMedium),
        const SizedBox(height: 12),
        SizedBox(height: 220, child: CarViewer(isRunning: _running)),
        const SizedBox(height: 12),
        _Selectors(
          driver: _driver,
          track: _track,
          enabled: !_running,
          onDriver: (d) => setState(() => _driver = d),
          onTrack: (t) => setState(() => _track = t),
        ),
        const SizedBox(height: 16),
        Center(
          child: Text(formatLapTime(_simulatedMs),
              style: theme.textTheme.displayMedium?.copyWith(fontFeatures: const [])),
        ),
        Center(
          child: Text(
            '${averageSpeedKmh(_track.lengthKm, _simulatedMs).toStringAsFixed(1)} km/h media',
            style: theme.textTheme.bodyMedium,
          ),
        ),
        const SizedBox(height: 16),
        FilledButton.icon(
          onPressed: _onMainButton,
          icon: Icon(_running ? Icons.flag : Icons.play_arrow),
          label: Text(_running ? 'Registrar vuelta' : 'Iniciar vuelta'),
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(56)),
        ),
        const SizedBox(height: 24),
        Text('Últimas vueltas en este dispositivo', style: theme.textTheme.titleMedium),
        for (final lap in _recent) _LapTile(lap: lap),
      ],
    );
  }
}

class _Selectors extends StatelessWidget {
  const _Selectors({
    required this.driver,
    required this.track,
    required this.enabled,
    required this.onDriver,
    required this.onTrack,
  });
  final Driver driver;
  final Track track;
  final bool enabled;
  final ValueChanged<Driver> onDriver;
  final ValueChanged<Track> onTrack;

  @override
  Widget build(BuildContext context) {
    return Row(children: [
      Expanded(
        child: DropdownButtonFormField<Driver>(
          initialValue: driver,
          decoration: const InputDecoration(labelText: 'Piloto'),
          items: [for (final d in drivers) DropdownMenuItem(value: d, child: Text(d.name))],
          onChanged: enabled ? (d) => d == null ? null : onDriver(d) : null,
        ),
      ),
      const SizedBox(width: 12),
      Expanded(
        child: DropdownButtonFormField<Track>(
          initialValue: track,
          decoration: const InputDecoration(labelText: 'Circuito'),
          items: [for (final t in tracks) DropdownMenuItem(value: t, child: Text(t.name))],
          onChanged: enabled ? (t) => t == null ? null : onTrack(t) : null,
        ),
      ),
    ]);
  }
}

class _LapTile extends StatelessWidget {
  const _LapTile({required this.lap});
  final LocalLap lap;

  @override
  Widget build(BuildContext context) {
    final (icon, color, label) = switch (lap.syncStatus) {
      SyncStatus.pending => (Icons.cloud_upload_outlined, Colors.amber, 'pendiente'),
      SyncStatus.synced => (Icons.cloud_done, Colors.green, 'sincronizada'),
      SyncStatus.rejected => (Icons.block, Colors.redAccent, 'rechazada'),
    };
    return ListTile(
      dense: true,
      leading: Icon(icon, color: color),
      title: Text('${formatLapTime(lap.lapMs)} · ${lap.driverName}'),
      subtitle: Text('${lap.trackId} · $label${lap.rejectReason == null ? '' : '\n${lap.rejectReason}'}'),
    );
  }
}
