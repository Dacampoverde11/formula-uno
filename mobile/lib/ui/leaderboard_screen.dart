import 'package:flutter/material.dart';

import '../data/race_repository.dart';
import '../domain/local_standings.dart';
import '../domain/models.dart';

/// Clasificación. Lee SIEMPRE primero de SQLite; la red solo entra al pulsar "Sincronizar".
class LeaderboardScreen extends StatefulWidget {
  const LeaderboardScreen({super.key, required this.repository});
  final RaceRepository repository;

  @override
  State<LeaderboardScreen> createState() => _LeaderboardScreenState();
}

class _LeaderboardScreenState extends State<LeaderboardScreen> {
  Track _track = tracks.first;
  List<LeaderboardRow> _rows = const [];
  int _pending = 0;
  bool _syncing = false;

  @override
  void initState() {
    super.initState();
    _loadLocal();
  }

  Future<void> _loadLocal() async {
    final rows = await widget.repository.leaderboard(_track.id);
    final pending = await widget.repository.pendingCount();
    if (!mounted) return;
    setState(() {
      _rows = rows;
      _pending = pending;
    });
  }

  Future<void> _sync() async {
    setState(() => _syncing = true);
    final report = await widget.repository.sync();
    await _loadLocal();
    if (!mounted) return;
    setState(() => _syncing = false);
    final message = report.ok
        ? 'Sincronizado: ${report.synced} subidas, ${report.rejected} rechazadas, '
            '${report.tracksUpdated} circuitos actualizados'
        : report.error!;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Clasificación')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _syncing ? null : _sync,
        icon: _syncing
            ? const SizedBox.square(dimension: 20, child: CircularProgressIndicator(strokeWidth: 2))
            : Badge(
                isLabelVisible: _pending > 0,
                label: Text('$_pending'),
                child: const Icon(Icons.sync),
              ),
        label: const Text('Sincronizar'),
      ),
      body: Column(children: [
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: Row(children: [
            for (final t in tracks)
              Padding(
                padding: const EdgeInsets.only(right: 8),
                child: ChoiceChip(
                  label: Text(t.name),
                  selected: t.id == _track.id,
                  onSelected: (_) {
                    setState(() => _track = t);
                    _loadLocal();
                  },
                ),
              ),
          ]),
        ),
        Expanded(
          child: _rows.isEmpty
              ? const Center(child: Text('Sin tiempos todavía. ¡Sal a pista!'))
              : ListView.builder(
                  itemCount: _rows.length,
                  itemBuilder: (_, i) => _RowTile(row: _rows[i]),
                ),
        ),
      ]),
    );
  }
}

class _RowTile extends StatelessWidget {
  const _RowTile({required this.row});
  final LeaderboardRow row;

  @override
  Widget build(BuildContext context) {
    final gap = row.position == 1 ? 'Líder' : '+${formatLapTime(row.gapMs)}';
    return ListTile(
      leading: CircleAvatar(child: Text('${row.position}')),
      title: Text(row.driverName),
      subtitle: Text('${formatLapTime(row.bestLapMs)} · $gap · ${row.lapsCount} vueltas'
          '${row.isProvisional ? ' · provisional (pendiente)' : ''}'),
      trailing: Text('${row.points} pts', style: Theme.of(context).textTheme.titleMedium),
    );
  }
}
