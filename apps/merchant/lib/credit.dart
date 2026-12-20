import 'package:material_ui/material_ui.dart';

import 'customers.dart';
import 'model.dart';
import 'ui.dart';

/// "Can I give khata?" for every customer, based on how they have paid back.
/// Advisory only: the owner always decides.
class CreditPage extends StatefulWidget {
  const CreditPage({super.key, required this.m});
  final KhataModel m;
  @override
  State<CreditPage> createState() => _CreditPageState();
}

class _CreditPageState extends State<CreditPage> {
  KhataModel get m => widget.m;
  int filter = 0; // 0 all, 1 pause, 2 careful, 3 ok

  @override
  void initState() {
    super.initState();
    m.loadRisk();
  }

  @override
  Widget build(BuildContext context) {
    final all = m.riskList;
    final counts = [all.length, for (final l in ['Pause new credit', 'Watch', 'OK']) all.where((r) => r['label'] == l).length];
    final list = filter == 0 ? all : all.where((r) => r['label'] == ['', 'Pause new credit', 'Watch', 'OK'][filter]).toList();
    return RefreshIndicator(
      onRefresh: m.loadRisk,
      child: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 96), children: [
        Text(m.t('creditTitle'), style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
        const SizedBox(height: 4),
        Text(m.t('creditSub'), style: const TextStyle(color: muted)),
        const SizedBox(height: 12),
        Wrap(spacing: 8, runSpacing: 8, children: [
          for (final (i, k) in [(0, 'all'), (1, 'verdictPause'), (2, 'verdictCareful'), (3, 'verdictGive')])
            ChoiceChip(
              label: Text('${m.t(k)} (${counts[i]})'),
              selected: filter == i,
              onSelected: (_) => setState(() => filter = i),
            ),
        ]),
        const SizedBox(height: 12),
        if (all.isEmpty) const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator())),
        for (final r in list) ...[CreditCard(m: m, r: r), const SizedBox(height: 10)],
        const SizedBox(height: 8),
        Row(children: [
          const Icon(Icons.info_outline, size: 18, color: muted),
          const SizedBox(width: 8),
          Expanded(child: Text(m.t('youDecide'), style: const TextStyle(color: muted))),
        ]),
      ]),
    );
  }
}

/// Verdict colour, icon and words for a risk label.
(Color, IconData, String) verdict(KhataModel m, String? label) => switch (label) {
      'Pause new credit' => (red, Icons.block, m.t('verdictPause')),
      'Watch' => (amber, Icons.warning_amber_rounded, m.t('verdictCareful')),
      _ => (green, Icons.check_circle, m.t('verdictGive')),
    };

/// Short, plain reasons from the payment facts.
List<String> creditReasons(KhataModel m, Map<String, dynamic> r) {
  final f = (r['facts'] as Map?)?.cast<String, dynamic>() ?? {};
  if (f['has_history'] != true) return [m.t('reasonNew')];
  final out = <String>[];
  final late = (f['late_count'] ?? 0) as int;
  final oldest = (f['oldest_unpaid_days'] ?? 0) as int;
  final last = f['last_payment_days'] as int?;
  final pct = f['repaid_pct'] as int?;
  if (late > 0) out.add(m.t('reasonLate', {'n': late}));
  if (oldest > 30) out.add(m.t('reasonOldest', {'n': oldest}));
  if (last == null) {
    out.add(m.t('reasonNeverPaid'));
  } else if (last > 14) {
    out.add(m.t('reasonLastPaid', {'n': last}));
  }
  if (pct != null && pct < 60) out.add(m.t('reasonRepaid', {'n': pct}));
  if (out.isEmpty) out.add(m.t('reasonGood'));
  return out.take(3).toList();
}

class CreditCard extends StatelessWidget {
  const CreditCard({super.key, required this.m, required this.r});
  final KhataModel m;
  final Map<String, dynamic> r;

  @override
  Widget build(BuildContext context) {
    final (color, icon, words) = verdict(m, r['label'] as String?);
    final f = (r['facts'] as Map?)?.cast<String, dynamic>() ?? {};
    final c = m.customers.firstWhere((c) => c['id'] == r['customer_id'], orElse: () => {'id': r['customer_id'], 'name': r['name']});
    return Card(
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18), side: BorderSide(color: color.withValues(alpha: .35))),
      child: InkWell(
        borderRadius: BorderRadius.circular(18),
        onTap: () => openCustomer(context, m, c),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Avatar('${r['name']}', size: 42),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('${r['name']}', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
                  Text('${m.t('owes')} ${f['outstanding'] ?? '₹0'}', style: const TextStyle(color: muted)),
                ]),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                decoration: BoxDecoration(color: color.withValues(alpha: .12), borderRadius: BorderRadius.circular(20)),
                child: Row(mainAxisSize: MainAxisSize.min, children: [
                  Icon(icon, size: 18, color: color),
                  const SizedBox(width: 4),
                  Text(words, style: TextStyle(color: color, fontWeight: FontWeight.w700)),
                ]),
              ),
            ]),
            const SizedBox(height: 10),
            for (final s in creditReasons(m, r))
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('•  ', style: TextStyle(color: color, fontWeight: FontWeight.w900)),
                  Expanded(child: Text(s)),
                ]),
              ),
            if (r['label'] == 'Watch') ...[
              const SizedBox(height: 6),
              Text(r['room'] == '₹0' ? m.t('askPartPayment') : m.t('suggestUpTo', {'amount': '${r['room']}'}),
                  style: const TextStyle(color: muted, fontSize: 13)),
            ],
          ]),
        ),
      ),
    );
  }
}
