import 'package:material_ui/material_ui.dart';

import 'home.dart' show riskColor, riskWord;
import 'join.dart';
import 'model.dart';
import 'ui.dart';

/// Everyone with what they owe, highest first. Search by name or number.
class CustomersPage extends StatefulWidget {
  const CustomersPage({super.key, required this.m});
  final KhataModel m;
  @override
  State<CustomersPage> createState() => _CustomersPageState();
}

class _CustomersPageState extends State<CustomersPage> {
  KhataModel get m => widget.m;
  String q = '';

  @override
  Widget build(BuildContext context) {
    final list = sortedCustomers(m, q);
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
        child: TextField(
          onChanged: (v) => setState(() => q = v),
          decoration: InputDecoration(hintText: m.t('searchCustomers'), prefixIcon: const Icon(Icons.search)),
        ),
      ),
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
        child: Row(children: [
          Expanded(
            child: FilledButton.icon(
              onPressed: () => showJoinQr(context, m),
              icon: Badge(isLabelVisible: m.joinRequests.isNotEmpty, label: Text('${m.joinRequests.length}'), child: const Icon(Icons.qr_code_2)),
              label: Text(m.t('showQr')),
            ),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: OutlinedButton.icon(
              onPressed: () => addCustomerFlow(context, m),
              icon: const Icon(Icons.person_add_alt_1),
              label: Text(m.t('addByHand')),
            ),
          ),
        ]),
      ),
      if (m.joinRequests.isNotEmpty) Padding(padding: const EdgeInsets.fromLTRB(16, 0, 16, 8), child: JoinRequests(m: m)),
      Expanded(
        child: RefreshIndicator(
          onRefresh: m.refresh,
          child: ListView.separated(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 96),
            itemCount: list.length,
            separatorBuilder: (_, _) => const SizedBox(height: 8),
            itemBuilder: (_, i) => CustomerTile(m: m, c: list[i], onTap: () => openCustomer(context, m, list[i])),
          ),
        ),
      ),
    ]);
  }
}

List<Map<String, dynamic>> sortedCustomers(KhataModel m, String q) {
  final s = q.trim().toLowerCase();
  final list = m.customers
      .where((c) => s.isEmpty || '${c['name']}'.toLowerCase().contains(s) || '${c['phone'] ?? ''}'.contains(s))
      .toList()
    ..sort((a, b) => ((b['due_paise'] ?? 0) as num).compareTo((a['due_paise'] ?? 0) as num));
  return list;
}

class CustomerTile extends StatelessWidget {
  const CustomerTile({super.key, required this.m, required this.c, required this.onTap});
  final KhataModel m;
  final Map<String, dynamic> c;
  final VoidCallback onTap;
  @override
  Widget build(BuildContext context) {
    final tt = Theme.of(context).textTheme;
    final due = (c['due_paise'] ?? 0) as num;
    final waiting = (c['waiting'] ?? 0) as num;
    final disputed = (c['disputed'] ?? 0) as num;
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Row(children: [
            Avatar('${c['name']}'),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('${c['name']}', style: tt.titleMedium),
                const SizedBox(height: 2),
                if (disputed > 0)
                  Pill(m.t('disputedHelp'), red)
                else if (waiting > 0)
                  Pill(m.t('waitingN', {'n': waiting}), amber)
                else
                  Text('${c['phone'] ?? ''}', style: tt.bodySmall),
              ]),
            ),
            Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
              Text(due > 0 ? '${c['due']}' : m.t('allPaid'),
                  style: TextStyle(fontSize: due > 0 ? 20 : 14, fontWeight: FontWeight.w800, color: due > 0 ? ink : green)),
              if (due > 0) Text(m.t('owes'), style: tt.bodySmall),
            ]),
          ]),
        ),
      ),
    );
  }
}

Future<void> openCustomer(BuildContext context, KhataModel m, Map<String, dynamic> c) async {
  m.select(c['id'] as int);
  await Navigator.push(context, MaterialPageRoute<void>(builder: (_) => CustomerPage(m: m)));
}

/// Lets the owner pick a customer for Give credit / Got payment.
Future<Map<String, dynamic>?> pickCustomer(BuildContext context, KhataModel m) {
  return showModalBottomSheet<Map<String, dynamic>>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (ctx) {
      var q = '';
      return StatefulBuilder(
        builder: (ctx, set) {
          final list = sortedCustomers(m, q);
          return DraggableScrollableSheet(
            expand: false,
            initialChildSize: .8,
            builder: (_, sc) => Column(children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                child: TextField(
                  autofocus: false,
                  onChanged: (v) => set(() => q = v),
                  decoration: InputDecoration(hintText: m.t('searchCustomers'), prefixIcon: const Icon(Icons.search)),
                ),
              ),
              ListTile(
                leading: const CircleAvatar(child: Icon(Icons.person_add_alt_1)),
                title: Text(m.t('addCustomerBtn'), style: const TextStyle(fontWeight: FontWeight.w600)),
                onTap: () async {
                  Navigator.pop(ctx);
                  await addCustomerFlow(context, m);
                },
              ),
              Expanded(
                child: ListView(controller: sc, children: [
                  for (final c in list)
                    ListTile(
                      minTileHeight: 64,
                      leading: Avatar('${c['name']}', size: 40),
                      title: Text('${c['name']}', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
                      trailing: Text('${c['due']}', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                      onTap: () => Navigator.pop(ctx, c),
                    ),
                ]),
              ),
            ]),
          );
        },
      );
    },
  );
}

Future<void> addCustomerFlow(BuildContext context, KhataModel m) async {
  final name = await askValue(context, m, m.t('addCustomerBtn'), m.t('name'));
  if (name == null || name.isEmpty || !context.mounted) return;
  final phone = await askValue(context, m, '${m.t('addCustomerBtn')} · $name', m.t('phoneOptional'), type: TextInputType.phone);
  if (phone == null) return;
  m.addCustomer(name, phone);
}

/// One customer: what they owe, two big actions, and their entries.
class CustomerPage extends StatelessWidget {
  const CustomerPage({super.key, required this.m});
  final KhataModel m;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: m,
      builder: (context, _) {
        final b = m.balance;
        final tt = Theme.of(context).textTheme;
        final name = '${b['name'] ?? ''}';
        final risk = m.risk;
        return Scaffold(
          appBar: AppBar(
            title: Text(name),
            actions: [
              PopupMenuButton<String>(
                onSelected: (v) async {
                  if (v == 'qr') {
                    final a = await askValue(context, m, m.t('simulateQr'), m.t('howMuch'), type: amountKeyboard);
                    if (a != null && a.isNotEmpty) await m.run('qr', data: {'amount': a});
                  }
                },
                itemBuilder: (_) => [PopupMenuItem(value: 'qr', child: Text(m.t('simulateQr')))],
              ),
            ],
          ),
          body: RefreshIndicator(
            onRefresh: m.refresh,
            child: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 32), children: [
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(m.t('owes'), style: tt.bodySmall?.copyWith(fontSize: 15)),
                    Text('${b['total'] ?? '₹0'}', style: tt.headlineMedium?.copyWith(fontSize: 40)),
                    const SizedBox(height: 12),
                    Row(children: [
                      _part(m.t('confirmed'), b['confirmed'], green, tt),
                      _part(m.t('unconfirmed'), b['unconfirmed'], amber, tt),
                      _part(m.t('disputed'), b['disputed'], red, tt),
                    ]),
                  ]),
                ),
              ),
              if (risk != null && risk['label'] != 'OK') ...[
                const SizedBox(height: 10),
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: riskColor(risk['label'] as String?).withValues(alpha: .08),
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Row(children: [
                    Icon(Icons.lightbulb_outline, color: riskColor(risk['label'] as String?)),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        '${m.t('suggestion')}: ${riskWord(m, risk['label'] as String?)}. '
                        '${((risk['reasons'] as List?) ?? []).firstOrNull ?? ''}. ${m.t('youDecide')}',
                        style: tt.bodyMedium,
                      ),
                    ),
                  ]),
                ),
              ],
              const SizedBox(height: 14),
              Row(children: [
                Expanded(
                  child: FilledButton.icon(
                    style: FilledButton.styleFrom(backgroundColor: amber),
                    icon: const Icon(Icons.add),
                    label: Text(m.t('giveCredit')),
                    onPressed: m.busy ? null : () => _amount(context, credit: true, name: name),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: FilledButton.icon(
                    style: FilledButton.styleFrom(backgroundColor: green),
                    icon: const Icon(Icons.currency_rupee),
                    label: Text(m.t('gotPayment')),
                    onPressed: m.busy ? null : () => _amount(context, credit: false, name: name),
                  ),
                ),
              ]),
              const SizedBox(height: 22),
              Text(m.t('recentEntries'), style: tt.titleLarge),
              const SizedBox(height: 8),
              if (m.rows.isEmpty) Text(m.t('noEntries'), style: tt.bodySmall),
              for (final r in m.rows) _entry(context, r, tt),
            ]),
          ),
        );
      },
    );
  }

  Widget _part(String label, Object? v, Color c, TextTheme tt) => Expanded(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            CircleAvatar(radius: 4, backgroundColor: c),
            const SizedBox(width: 6),
            Flexible(child: Text(label, style: tt.bodySmall, overflow: TextOverflow.ellipsis)),
          ]),
          Text('${v ?? '₹0'}', style: tt.titleMedium),
        ]),
      );

  Widget _entry(BuildContext context, Map<String, dynamic> r, TextTheme tt) {
    final status = r['status'] as String;
    final (label, color) = statusLabel(m, status);
    final paid = r['type'] == 'payment';
    final old = status == 'VOID' || status == 'SUPERSEDED';
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Card(
        child: InkWell(
          borderRadius: BorderRadius.circular(20),
          onTap: old ? null : () => _entryActions(context, r),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Row(children: [
              CircleAvatar(
                backgroundColor: paid ? const Color(0xFFE3F8F2) : const Color(0xFFFFF2E5),
                child: Icon(paid ? Icons.south_west : Icons.north_east, color: paid ? green : amber),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('${m.t(paid ? 'payment' : 'credit')} · ${r['date']}', style: tt.titleMedium),
                  const SizedBox(height: 4),
                  Pill(label, color),
                ]),
              ),
              Text('${paid ? '−' : '+'}${r['amount']}',
                  style: TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                    color: old ? muted : ink,
                    decoration: old ? TextDecoration.lineThrough : null,
                  )),
            ]),
          ),
        ),
      ),
    );
  }

  Future<void> _amount(BuildContext context, {required bool credit, required String name}) async {
    final a = await askValue(context, m, '${m.t(credit ? 'giveCredit' : 'gotPayment')} · $name', m.t('howMuch'), type: amountKeyboard);
    if (a == null || a.isEmpty) return;
    credit ? m.giveCredit(name, a) : m.gotPayment(name, a);
  }

  Future<void> _entryActions(BuildContext context, Map<String, dynamic> r) async {
    final status = r['status'] as String;
    final id = r['id'] as int;
    final choice = await showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text(m.t('whatToDo'), style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 8),
          if (status == 'DISPUTED')
            ListTile(minTileHeight: 60, leading: const Icon(Icons.edit), title: Text(m.t('correctAmount')), onTap: () => Navigator.pop(ctx, 'correct')),
          if (status == 'UNCONFIRMED' || status == 'PENDING_CONFIRMATION')
            ListTile(minTileHeight: 60, leading: const Icon(Icons.send), title: Text(m.t('resend')), onTap: () => Navigator.pop(ctx, 'resend')),
          ListTile(
            minTileHeight: 60,
            leading: const Icon(Icons.cancel_outlined, color: red),
            title: Text(m.t('voidEntry'), style: const TextStyle(color: red)),
            onTap: () => Navigator.pop(ctx, 'void'),
          ),
          const SizedBox(height: 8),
        ]),
      ),
    );
    if (choice == null || !context.mounted) return;
    if (choice == 'correct') {
      final a = await askValue(context, m, m.t('correctAmount'), m.t('howMuch'), type: amountKeyboard);
      if (a != null && a.isNotEmpty) await m.run('correct', data: {'eid': id, 'amount': a});
    } else {
      await m.run(choice, data: {'eid': id});
    }
  }
}
