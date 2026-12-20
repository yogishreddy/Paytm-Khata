import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'agent_inbox.dart';
import 'credit.dart';
import 'customers.dart';
import 'guide.dart';
import 'join.dart';
import 'model.dart';
import 'ui.dart';
import 'voice.dart';
import 'waiting.dart';

/// Bottom tabs: Speak, Customers, Waiting. Shows the review sheet whenever an
/// entry needs the owner's OK, on any tab.
class HomeShell extends StatefulWidget {
  const HomeShell({super.key, required this.m});
  final KhataModel m;
  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  KhataModel get m => widget.m;
  int tab = 0;
  String? _shownDraft;
  late final StreamSubscription<String> _notices;

  @override
  void initState() {
    super.initState();
    m.addListener(_onChange);
    _notices = m.notices.stream.listen((msg) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(msg, style: const TextStyle(fontSize: 16)), behavior: SnackBarBehavior.floating));
    });
    m.start();
  }

  @override
  void dispose() {
    m.removeListener(_onChange);
    _notices.cancel();
    super.dispose();
  }

  bool _sheetOpen = false;

  void _onChange() {
    if (m.pending == null && !_sheetOpen) _shownDraft = null;
    WidgetsBinding.instance.addPostFrameCallback((_) => _maybeReview());
    if (mounted) setState(() {});
  }

  /// Opens the review sheet for a new draft. One sheet at a time: when a draft
  /// leads to another (new customer, then their first entry) it opens after.
  Future<void> _maybeReview() async {
    final d = m.pending;
    final id = d?['pending_id']?.toString();
    if (!mounted || _sheetOpen || d == null || id == _shownDraft) return;
    _shownDraft = id;
    _sheetOpen = true;
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      isDismissible: false,
      enableDrag: false,
      builder: (_) => ReviewSheet(m: m, draft: d),
    );
    _sheetOpen = false;
    _maybeReview();
  }

  @override
  Widget build(BuildContext context) {
    final waitingCount = m.waiting.length;
    return Scaffold(
      appBar: AppBar(
        title: const Brand(),
        actions: [
          IconButton(
            tooltip: m.t('newCustomerQr'),
            onPressed: () => showJoinQr(context, m),
            icon: Badge(isLabelVisible: m.joinRequests.isNotEmpty, label: Text('${m.joinRequests.length}'), child: const Icon(Icons.qr_code_2)),
          ),
          LangButton(lang: m.lang, onPick: m.setLang),
          PopupMenuButton<String>(
            icon: const Icon(Icons.more_vert),
            onSelected: (v) => v == 'history' ? showHistory(context, m) : m.logout(),
            itemBuilder: (_) => [
              PopupMenuItem(value: 'history', child: ListTile(leading: const Icon(Icons.history), title: Text(m.t('history')))),
              PopupMenuItem(value: 'logout', child: ListTile(leading: const Icon(Icons.logout), title: Text(m.t('logout')))),
            ],
          ),
        ],
      ),
      body: Column(children: [
        if (m.offline)
          MaterialBanner(
            backgroundColor: const Color(0xFFFFF4E0),
            leading: const Icon(Icons.wifi_off, color: amber),
            content: Text(m.t('offline')),
            actions: [TextButton(onPressed: m.refresh, child: Text(m.t('retry')))],
          ),
        Expanded(
          child: m.state == null
              ? Center(child: Column(mainAxisSize: MainAxisSize.min, children: [
                  const CircularProgressIndicator(),
                  const SizedBox(height: 16),
                  Text(m.t('connecting')),
                ]))
              : IndexedStack(index: tab, children: [
                  SpeakPage(m: m),
                  CustomersPage(m: m),
                  CreditPage(m: m),
                  WaitingPage(m: m),
                ]),
        ),
      ]),
      bottomNavigationBar: NavigationBar(
        selectedIndex: tab,
        onDestinationSelected: (i) {
          setState(() => tab = i);
          if (i == 2) m.loadRisk();
        },
        destinations: [
          NavigationDestination(icon: const Icon(Icons.mic_none), selectedIcon: const Icon(Icons.mic), label: m.t('tabSpeak')),
          NavigationDestination(icon: const Icon(Icons.people_outline), selectedIcon: const Icon(Icons.people), label: m.t('tabCustomers')),
          NavigationDestination(icon: const Icon(Icons.verified_user_outlined), selectedIcon: const Icon(Icons.verified_user), label: m.t('tabCredit')),
          NavigationDestination(
            icon: Badge(isLabelVisible: waitingCount > 0, label: Text('$waitingCount'), child: const Icon(Icons.schedule)),
            label: m.t('tabWaiting'),
          ),
        ],
      ),
    );
  }
}

class SpeakPage extends StatefulWidget {
  const SpeakPage({super.key, required this.m});
  final KhataModel m;
  @override
  State<SpeakPage> createState() => _SpeakPageState();
}

class _SpeakPageState extends State<SpeakPage> {
  KhataModel get m => widget.m;
  final _q = TextEditingController();

  @override
  Widget build(BuildContext context) {
    final tt = Theme.of(context).textTheme;
    return RefreshIndicator(
      onRefresh: m.refresh,
      child: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 24), children: [
        Text('${m.t('greeting')}, ${m.state?['shop'] ?? ''}', style: tt.bodySmall?.copyWith(fontSize: 15)),
        const SizedBox(height: 12),
        _owedCard(tt),
        const SizedBox(height: 10),
        AgentCard(m: m),
        const SizedBox(height: 18),
        Center(child: MicButton(m: m)),
        const SizedBox(height: 14),
        Center(child: Text(_status(), style: tt.titleMedium?.copyWith(color: muted), textAlign: TextAlign.center)),
        const SizedBox(height: 18),
        if (m.heard.isNotEmpty) _bubble(m.t('youSaid'), m.heard, tt, mine: true),
        if (m.answer.isNotEmpty) m.guideActive ? GuideCard(m: m) : _answer(tt),
        if (m.heard.isEmpty && m.answer.isEmpty)
          Center(child: Text(m.t('example'), style: tt.bodySmall, textAlign: TextAlign.center)),
        const SizedBox(height: 18),
        TextField(
          controller: _q,
          textInputAction: TextInputAction.send,
          onSubmitted: (v) {
            m.ask(v);
            _q.clear();
          },
          decoration: InputDecoration(
            hintText: m.t('orType'),
            suffixIcon: IconButton(
              icon: const Icon(Icons.send_rounded, color: navy),
              onPressed: () {
                m.ask(_q.text);
                _q.clear();
              },
            ),
          ),
        ),
        const SizedBox(height: 18),
        Row(children: [
          _tile(Icons.add_circle_outline, m.t('giveCredit'), amber, () => _quick(credit: true)),
          const SizedBox(width: 10),
          _tile(Icons.payments_outlined, m.t('gotPayment'), green, () => _quick(credit: false)),
          const SizedBox(width: 10),
          _tile(Icons.person_add_alt_1, m.t('newCustomer'), navy, m.startGuide),
        ]),
      ]),
    );
  }

  String _status() {
    final v = m.voice;
    if (v.listening) return m.t(m.tapMode ? 'listeningTap' : 'listening');
    if (m.busy) return m.t('thinking');
    if (v.speaking) return m.t('speaking');
    return m.t('tapOrHoldHint');
  }

  Widget _owedCard(TextTheme tt) => Container(
        padding: const EdgeInsets.all(20),
        decoration: BoxDecoration(
          gradient: const LinearGradient(colors: [Color(0xFF032F68), Color(0xFF0A4F8F)]),
          borderRadius: BorderRadius.circular(22),
        ),
        child: Row(children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(m.t('totalOwed'), style: const TextStyle(color: Colors.white70, fontSize: 15)),
              const SizedBox(height: 4),
              Text('${m.state?['total_due'] ?? '₹0'}',
                  style: const TextStyle(color: Colors.white, fontSize: 34, fontWeight: FontWeight.w800)),
            ]),
          ),
          Icon(m.voice.tier == VoiceTier.server ? Icons.graphic_eq : Icons.phone_android, color: cyan, size: 30),
        ]),
      );

  Widget _bubble(String label, String text, TextTheme tt, {bool mine = false}) => Align(
        alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
        child: Container(
          margin: const EdgeInsets.only(bottom: 10, left: 40),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          decoration: BoxDecoration(color: const Color(0xFFE6F6FD), borderRadius: BorderRadius.circular(18)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
            Text(label, style: tt.bodySmall),
            Text(text, style: tt.bodyLarge),
          ]),
        ),
      );

  Widget _answer(TextTheme tt) {
    final r = m.reply;
    final choices = (r['choices'] as List?) ?? [];
    final ranks = (r['ranks'] as List?) ?? [];
    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(18, 14, 8, 16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text(m.answer, style: tt.bodyLarge?.copyWith(fontSize: 19, fontWeight: FontWeight.w600))),
            IconButton(icon: const Icon(Icons.volume_up_rounded, color: navy), onPressed: () => m.voice.say(m.answer, m.lang)),
            if (!m.busy && m.pending == null)
              IconButton(tooltip: m.t('close'), icon: const Icon(Icons.close_rounded, color: muted), onPressed: m.clearTalk),
          ]),
          if (choices.isNotEmpty || r['duplicate_customer'] != null || r['ask_add_customer'] != null) ...[
            const SizedBox(height: 10),
            Wrap(spacing: 10, runSpacing: 10, children: [
              for (final c in choices) FilledButton.tonal(onPressed: () => m.ask(c['name'] as String), child: Text(c['name'] as String)),
              if (r['duplicate_customer'] != null)
                OutlinedButton(onPressed: () => m.ask('add new'), child: Text('+ ${r['duplicate_customer']}')),
              if (r['ask_add_customer'] != null)
                FilledButton(onPressed: () => m.ask('yes'), child: Text('+ ${r['ask_add_customer']}')),
            ]),
          ],
          for (final x in ranks.take(5)) _rank(x as Map<String, dynamic>, tt),
          if (ranks.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 6, right: 10),
              child: Text('${m.t('suggestion')} · ${m.t('youDecide')}', style: tt.bodySmall),
            ),
        ]),
      ),
    );
  }

  Widget _rank(Map<String, dynamic> x, TextTheme tt) => Padding(
        padding: const EdgeInsets.only(top: 10, right: 10),
        child: Row(children: [
          Avatar(x['name'] as String, size: 38),
          const SizedBox(width: 10),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(x['name'] as String, style: tt.titleMedium),
              Text(((x['reasons'] as List?) ?? []).join(' · '), style: tt.bodySmall),
            ]),
          ),
          Pill(riskWord(m, x['label'] as String?), riskColor(x['label'] as String?)),
        ]),
      );

  Widget _tile(IconData icon, String label, Color color, VoidCallback onTap) => Expanded(
        child: Material(
          color: Colors.white,
          borderRadius: BorderRadius.circular(18),
          child: InkWell(
            borderRadius: BorderRadius.circular(18),
            onTap: m.busy ? null : onTap,
            child: Container(
              height: 96,
              decoration: BoxDecoration(borderRadius: BorderRadius.circular(18), border: Border.all(color: const Color(0xFFE3EAF3))),
              child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                Icon(icon, color: color, size: 30),
                const SizedBox(height: 6),
                Text(label, textAlign: TextAlign.center, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
              ]),
            ),
          ),
        ),
      );

  /// Give credit / Got payment from the Speak tab: pick a customer, then an amount.
  Future<void> _quick({required bool credit}) async {
    final c = await pickCustomer(context, m);
    if (c == null || !mounted) return;
    final amt = await askValue(context, m, '${credit ? m.t('giveCredit') : m.t('gotPayment')} · ${c['name']}', m.t('howMuch'),
        type: amountKeyboard);
    if (amt == null || amt.isEmpty) return;
    credit ? m.giveCredit(c['name'] as String, amt) : m.gotPayment(c['name'] as String, amt);
  }
}

String riskWord(KhataModel m, String? label) =>
    label == 'Pause new credit' ? m.t('riskPause') : label == 'Watch' ? m.t('riskWatch') : m.t('riskOk');
Color riskColor(String? label) => label == 'Pause new credit' ? red : label == 'Watch' ? amber : green;

/// Large round hold-to-talk button. Pressing it stops any reply (barge-in).
class MicButton extends StatelessWidget {
  const MicButton({super.key, required this.m});
  final KhataModel m;
  @override
  Widget build(BuildContext context) {
    final on = m.voice.listening;
    final level = on ? m.voice.level : 0.0;
    return Semantics(
      button: true,
      label: m.t('tapOrHold'),
      child: Listener(
        onPointerDown: (_) {
          HapticFeedback.mediumImpact();
          m.micDown();
        },
        onPointerUp: (_) => m.micUp(),
        onPointerCancel: (_) => m.micUp(),
        child: SizedBox(
          width: 200,
          height: 200,
          child: Stack(alignment: Alignment.center, children: [
            // Loudness ring: grows with the voice so the owner can see it is hearing them.
            AnimatedContainer(
              duration: const Duration(milliseconds: 90),
              width: on ? 170 + 30 * level : 150,
              height: on ? 170 + 30 * level : 150,
              decoration: BoxDecoration(shape: BoxShape.circle, color: (on ? green : cyan).withValues(alpha: on ? .18 + .2 * level : .12)),
            ),
            AnimatedContainer(
              duration: const Duration(milliseconds: 160),
              width: on ? 160 : 150,
              height: on ? 160 : 150,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: on ? green : navy,
                boxShadow: [BoxShadow(color: (on ? green : cyan).withValues(alpha: .35), blurRadius: on ? 30 : 22, spreadRadius: on ? 6 : 2)],
              ),
              child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                Icon(on ? (m.tapMode ? Icons.stop_rounded : Icons.graphic_eq) : Icons.mic, color: Colors.white, size: 56),
                const SizedBox(height: 4),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 14),
                  child: Text(m.t(on ? (m.tapMode ? 'tapToStop' : 'letGo') : 'tapOrHold'),
                      textAlign: TextAlign.center, maxLines: 2, style: const TextStyle(color: Colors.white, fontSize: 13, fontWeight: FontWeight.w600)),
                ),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

/// Review before saving: big text, big buttons, phone and consent when needed.
class ReviewSheet extends StatefulWidget {
  const ReviewSheet({super.key, required this.m, required this.draft});
  final KhataModel m;
  final Map<String, dynamic> draft;
  @override
  State<ReviewSheet> createState() => _ReviewSheetState();
}

class _ReviewSheetState extends State<ReviewSheet> {
  late final _phone = TextEditingController(text: (widget.draft['phone'] ?? '').toString());
  bool _agree = false;
  bool _saving = false;

  @override
  Widget build(BuildContext context) {
    final m = widget.m, d = widget.draft, tt = Theme.of(context).textTheme;
    final isCustomer = d['kind'] == 'customer';
    final credit = d['type'] == 'credit';
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + MediaQuery.of(context).viewInsets.bottom),
      child: SafeArea(
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(m.t(isCustomer ? 'reviewNewCustomer' : 'reviewBeforeSaving'), style: tt.bodySmall?.copyWith(fontSize: 15)),
          const SizedBox(height: 12),
          if (!isCustomer && d['amount'] != null)
            Row(children: [
              Avatar((d['name'] ?? '?').toString()),
              const SizedBox(width: 12),
              Expanded(child: Text('${d['name'] ?? ''}', style: tt.titleLarge)),
              Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                Text('${d['amount']}', style: tt.headlineMedium?.copyWith(color: credit ? amber : green)),
                Text(m.t(credit ? 'credit' : 'payment'), style: tt.bodySmall),
              ]),
            ]),
          const SizedBox(height: 10),
          Text((d['say'] ?? '').toString(), style: tt.bodyLarge),
          if (d['need_consent'] == true) ...[
            const SizedBox(height: 14),
            TextField(
              controller: _phone,
              keyboardType: TextInputType.phone,
              style: const TextStyle(fontSize: 20),
              decoration: InputDecoration(labelText: m.t(isCustomer ? 'phoneOptional' : 'phoneRequired')),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _agree,
              onChanged: (v) => setState(() => _agree = v ?? false),
              title: Text(m.t('consentAgree'), style: tt.bodyMedium),
            ),
          ],
          const SizedBox(height: 16),
          Row(children: [
            Expanded(
              child: OutlinedButton(
                onPressed: _saving
                    ? null
                    : () async {
                        Navigator.pop(context);
                        await m.cancel();
                      },
                child: Text(m.t('cancel')),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              flex: 2,
              child: FilledButton.icon(
                style: FilledButton.styleFrom(backgroundColor: green),
                icon: _saving
                    ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                    : const Icon(Icons.check_rounded),
                label: Text(m.t('yesSave')),
                onPressed: _saving
                    ? null
                    : () async {
                        setState(() => _saving = true);
                        await m.save(d, phone: _phone.text.trim(), agree: _agree);
                        if (context.mounted) Navigator.pop(context);
                      },
              ),
            ),
          ]),
        ]),
      ),
    );
  }
}

/// Plain history list from the audit log.
void showHistory(BuildContext context, KhataModel m) {
  String word(String e) => switch (e) {
        'BLOCKED' => m.t('blocked'),
        'SENT' || 'RESENT_REQUEST' => m.t('linkSent'),
        'CONFIRMED' => m.t('confirmed'),
        'DISPUTED' => m.t('disputed'),
        'UNCONFIRMED' => m.t('unconfirmed'),
        'VERIFIED_BY_PAYMENT' => m.t('verifiedByPayment'),
        'VOID' => m.t('void'),
        _ => e.replaceAll('_', ' ').toLowerCase(),
      };
  showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => DraggableScrollableSheet(
      expand: false,
      initialChildSize: .75,
      builder: (_, sc) => ListView(controller: sc, padding: const EdgeInsets.symmetric(horizontal: 16), children: [
        Text(m.t('history'), style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 8),
        for (final a in m.history)
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: Icon(a['event'] == 'BLOCKED' ? Icons.block : Icons.receipt_long_outlined,
                color: a['event'] == 'BLOCKED' ? red : muted),
            title: Text('${word(a['event'] as String)}${a['name'] != null ? ' · ${a['name']}' : ''}'),
            subtitle: Text(_when((a['ts'] as num).toDouble())),
          ),
      ]),
    ),
  );
}

String _when(double ts) {
  final d = DateTime.fromMillisecondsSinceEpoch((ts * 1000).round());
  String two(int n) => n.toString().padLeft(2, '0');
  return '${two(d.day)}/${two(d.month)}/${d.year}  ${two(d.hour)}:${two(d.minute)}';
}
