import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import 'model.dart';
import 'ui.dart';

/// Small card on the Speak page: what the collections agent planned today.
class CollectionsCard extends StatelessWidget {
  const CollectionsCard({super.key, required this.m});
  final KhataModel m;

  @override
  Widget build(BuildContext context) {
    final c = m.collections;
    if (c == null) return const SizedBox.shrink();
    final n = ((c['plan'] as List?) ?? []).length;
    return Card(
      margin: EdgeInsets.zero,
      child: InkWell(
        borderRadius: BorderRadius.circular(18),
        onTap: () => showCollections(context, m),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 14, 12, 14),
          child: Row(children: [
            Container(
              width: 44,
              height: 44,
              decoration: BoxDecoration(color: green.withValues(alpha: .12), shape: BoxShape.circle),
              child: const Icon(Icons.currency_rupee, color: green),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(m.t('collectTitle'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
                Text(n == 0 ? m.t('collectNone') : m.t('collectReady', {'n': n, 'amount': '${c['total']}'}), style: const TextStyle(color: muted)),
              ]),
            ),
            const Icon(Icons.chevron_right, color: muted),
          ]),
        ),
      ),
    );
  }
}

Future<void> showCollections(BuildContext context, KhataModel m) {
  return Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => CollectionsPage(m: m)));
}

/// The collections agent's plan: the owner approves each reminder before it goes out.
class CollectionsPage extends StatefulWidget {
  const CollectionsPage({super.key, required this.m});
  final KhataModel m;
  @override
  State<CollectionsPage> createState() => _CollectionsPageState();
}

class _CollectionsPageState extends State<CollectionsPage> {
  KhataModel get m => widget.m;
  final skipped = <int>{};
  final sent = <int>{};
  final open = <int>{};

  @override
  void initState() {
    super.initState();
    m.loadCollections();
  }

  Future<void> _send(Map<String, dynamic> x) async {
    final id = x['customer_id'] as int;
    await launchUrl(Uri.parse(x['wa_url'] as String), mode: LaunchMode.externalApplication);
    final err = await m.markReminded(id, '${x['tone']}');
    if (!mounted) return;
    if (err == null) {
      setState(() => sent.add(id));
    } else {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(err)));
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: m,
      builder: (context, _) {
        final c = m.collections;
        final plan = ((c?['plan'] as List?) ?? []).cast<Map<String, dynamic>>();
        final skip = ((c?['skipped'] as List?) ?? []).cast<Map<String, dynamic>>();
        final rep = (c?['report'] as Map?)?.cast<String, dynamic>() ?? {};
        final todo = plan.where((x) => !skipped.contains(x['customer_id']) && !sent.contains(x['customer_id'])).toList();
        return Scaffold(
          appBar: AppBar(title: Text(m.t('collectTitle'))),
          body: c == null
              ? const Center(child: CircularProgressIndicator())
              : RefreshIndicator(
                  onRefresh: m.loadCollections,
                  child: ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 32), children: [
                    // Agent briefing, also spoken on tap.
                    Container(
                      padding: const EdgeInsets.all(16),
                      decoration: BoxDecoration(color: navy, borderRadius: BorderRadius.circular(20)),
                      child: Row(children: [
                        Expanded(
                          child: Text('${c['say'] ?? ''}', style: const TextStyle(color: Colors.white, fontSize: 17, height: 1.35)),
                        ),
                        IconButton(
                          tooltip: m.t('listen'),
                          onPressed: () => unawaited(m.voice.say('${c['say'] ?? ''}', m.lang)),
                          icon: const Icon(Icons.volume_up, color: cyan),
                        ),
                      ]),
                    ),
                    const SizedBox(height: 10),
                    Row(children: [
                      const Icon(Icons.verified_user_outlined, size: 18, color: green),
                      const SizedBox(width: 6),
                      Expanded(child: Text(m.t('collectRules'), style: const TextStyle(color: muted, fontSize: 13))),
                    ]),
                    if ((rep['reminded'] ?? 0) as int > 0) ...[
                      const SizedBox(height: 10),
                      Pill(m.t('collectResult', {'n': rep['paid'] ?? 0, 'of': rep['reminded'] ?? 0, 'amount': '${rep['collected']}'}), green),
                    ],
                    const SizedBox(height: 16),
                    if (todo.isEmpty)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 24),
                        child: Center(child: Text(m.t('collectAllDone'), style: const TextStyle(fontSize: 16, color: muted))),
                      ),
                    for (final x in plan)
                      if (!skipped.contains(x['customer_id'])) ...[_card(x), const SizedBox(height: 10)],
                    if (skip.isNotEmpty) ...[
                      const SizedBox(height: 12),
                      Text(m.t('collectSkipped'), style: const TextStyle(fontWeight: FontWeight.w700)),
                      const SizedBox(height: 6),
                      for (final s in skip)
                        ListTile(
                          dense: true,
                          contentPadding: EdgeInsets.zero,
                          leading: Avatar('${s['name']}', size: 34),
                          title: Text('${s['name']} · ${s['due']}'),
                          subtitle: Text(m.t('why_${s['why']}')),
                        ),
                    ],
                  ]),
                ),
        );
      },
    );
  }

  Widget _card(Map<String, dynamic> x) {
    final id = x['customer_id'] as int;
    final done = sent.contains(id);
    final (color, word) = switch (x['tone']) {
      'firm' => (red, m.t('toneFirm')),
      'due' => (amber, m.t('toneDue')),
      _ => (green, m.t('toneGentle')),
    };
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Avatar('${x['name']}', size: 42),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('${x['name']}', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
                Text('${x['due']} · ${m.t('daysOld', {'n': x['oldest_days'] ?? 0})}', style: const TextStyle(color: muted)),
              ]),
            ),
            Pill(word, color),
          ]),
          if ((x['ignored'] ?? 0) as int >= 2)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(m.t('ignoredTwice'), style: const TextStyle(color: red, fontSize: 13)),
            ),
          const SizedBox(height: 8),
          InkWell(
            onTap: () => setState(() => open.contains(id) ? open.remove(id) : open.add(id)),
            child: Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: page, borderRadius: BorderRadius.circular(12)),
              child: Text('${x['message']}', maxLines: open.contains(id) ? null : 2, overflow: open.contains(id) ? null : TextOverflow.ellipsis),
            ),
          ),
          const SizedBox(height: 10),
          if (done)
            Row(children: [
              const Icon(Icons.check_circle, color: green),
              const SizedBox(width: 8),
              Text(m.t('reminderSent'), style: const TextStyle(color: green, fontWeight: FontWeight.w700)),
            ])
          else
            Row(children: [
              Expanded(
                child: OutlinedButton(onPressed: () => setState(() => skipped.add(id)), child: Text(m.t('skipToday'))),
              ),
              const SizedBox(width: 10),
              Expanded(
                flex: 2,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(backgroundColor: green),
                  onPressed: () => _send(x),
                  icon: const Icon(Icons.send),
                  label: Text(m.t('sendWhatsApp')),
                ),
              ),
            ]),
        ]),
      ),
    );
  }
}
