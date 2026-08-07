import 'package:flutter/material.dart';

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

class DashboardScreen extends StatelessWidget {
  const DashboardScreen({super.key});
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('MTS TenderPro — Namibia'), backgroundColor: const Color(0xFF0D2A54)),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('Procurement Command Centre', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w900)),
          const SizedBox(height: 8),
          const Text('NAD • Africa/Windhoek • Offline queue: 0 • Sync: idle', style: TextStyle(color: Colors.grey)),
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
