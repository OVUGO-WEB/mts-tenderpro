import 'package:flutter/material.dart';

import 'models/sync_models.dart';
import 'services/sync_service.dart';

void main() => runApp(const TenderProApp());

class TenderProApp extends StatelessWidget {
  const TenderProApp({super.key});
  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'MTS TenderPro',
      theme: ThemeData(primarySwatch: Colors.indigo, useMaterial3: true),
      home: const DashboardScreen(),
    );
  }
}

/// Live sync badge. Falls back to a neutral label until [SyncService.start]
/// has been wired up by the app bootstrap.
class SyncStatusBar extends StatelessWidget {
  const SyncStatusBar({super.key, this.service});

  final SyncService? service;

  static Color _colorFor(SyncStatusSnapshot s) {
    if (s.conflictCount > 0) return const Color(0xFFB45309); // AMBER attention
    if (s.failedCount > 0) return const Color(0xFFB91C1C); // RED critical
    if (s.phase == SyncPhase.offline) return Colors.grey; // GREY unknown
    if (s.isClean) return const Color(0xFF15803D); // GREEN verified
    return const Color(0xFF1D4ED8); // BLUE info
  }

  @override
  Widget build(BuildContext context) {
    final svc = service;
    if (svc == null) {
      return const Text(
        'NAD • Africa/Windhoek • Sync: not started',
        style: TextStyle(color: Colors.grey),
      );
    }
    return StreamBuilder<SyncStatusSnapshot>(
      stream: svc.statusStream,
      initialData: svc.status,
      builder: (context, snapshot) {
        final s = snapshot.data ?? svc.status;
        return Row(children: [
          Icon(Icons.circle, size: 10, color: _colorFor(s)),
          const SizedBox(width: 6),
          Expanded(
            child: Text(
              'NAD • Africa/Windhoek • ${s.label}',
              style: TextStyle(color: _colorFor(s)),
            ),
          ),
        ]);
      },
    );
  }
}

class DashboardScreen extends StatelessWidget {
  const DashboardScreen({super.key, this.syncService});

  final SyncService? syncService;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('MTS TenderPro — Namibia'), backgroundColor: const Color(0xFF0D2A54)),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('Procurement Command Centre', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w900)),
          const SizedBox(height: 8),
          SyncStatusBar(service: syncService),
          const SizedBox(height: 16),
          Card(child: ListTile(title: const Text('Closing Today: 0'), subtitle: const Text('Closing This Week: 2'), trailing: const Icon(Icons.warning, color: Colors.amber))),
          const SizedBox(height: 12),
          ElevatedButton.icon(onPressed: () {}, icon: const Icon(Icons.camera_alt), label: const Text('Camera Scanner (42 pages → OCR QUEUED)')),
          const SizedBox(height: 8),
          const Text('Offline-first: view tenders, capture docs, review BoQ, enter prices — syncs when online without silent overwrites.', style: TextStyle(fontSize: 12, color: Colors.grey)),
        ]),
      ),
      bottomNavigationBar: BottomNavigationBar(items: const [
        BottomNavigationBarItem(icon: Icon(Icons.dashboard), label: 'Dashboard'),
        BottomNavigationBarItem(icon: Icon(Icons.camera_alt), label: 'Scan'),
        BottomNavigationBarItem(icon: Icon(Icons.description), label: 'Tenders'),
        BottomNavigationBarItem(icon: Icon(Icons.people), label: 'Suppliers'),
      ]),
    );
  }
}
