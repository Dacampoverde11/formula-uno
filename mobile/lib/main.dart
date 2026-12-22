import 'package:flutter/material.dart';

import 'data/lap_local_store.dart';
import 'data/local_database.dart';
import 'data/race_api_client.dart';
import 'data/race_repository.dart';
import 'ui/leaderboard_screen.dart';
import 'ui/race_screen.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final database = await LocalDatabase.open();
  final repository = RaceRepository(store: LapLocalStore(database), api: RaceApiClient());
  runApp(FormulaUnoApp(repository: repository));
}

class FormulaUnoApp extends StatelessWidget {
  const FormulaUnoApp({super.key, required this.repository});
  final RaceRepository repository;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Formula Uno',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.red, brightness: Brightness.dark),
        useMaterial3: true,
      ),
      home: HomeShell(repository: repository),
    );
  }
}

class HomeShell extends StatefulWidget {
  const HomeShell({super.key, required this.repository});
  final RaceRepository repository;

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  var _tab = 0;

  @override
  Widget build(BuildContext context) {
    // Sin IndexedStack a propósito: cada pantalla se reconstruye al entrar y
    // relee SQLite, así siempre muestra lo último guardado.
    final body = _tab == 0
        ? RaceScreen(repository: widget.repository)
        : LeaderboardScreen(repository: widget.repository);
    return Scaffold(
      body: SafeArea(child: body),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (index) => setState(() => _tab = index),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.sports_motorsports), label: 'Carrera'),
          NavigationDestination(icon: Icon(Icons.leaderboard), label: 'Clasificación'),
        ],
      ),
    );
  }
}
