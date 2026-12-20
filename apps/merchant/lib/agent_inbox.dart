import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import 'customers.dart';
import 'model.dart';
import 'ui.dart';

/// Home card: the Khata Agent's briefing and how many suggestions wait.
class AgentCard extends StatelessWidget {
  const AgentCard({super.key, required this.m});
  final KhataModel m;

  @override
  Widget build(BuildContext context) {
    final run = m.agentRun;
    final n = m.agentActions.length;
    final working = m.agentWorking && run == null;
    return Card(
      margin: EdgeInsets.zero,
      color: const Color(0xFFEFF8FF),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20), side: const BorderSide(color: Color(0xFFBFE6FA))),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: () => showAgentInbox(context, m),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              const AgentBadge(),
              const SizedBox(width: 10),
              Expanded(child: Text(m.t('agentName'), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16, color: navy))),
              if (m.agentWorking)
                const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
              else if (n > 0)
                Pill(m.t('agentSuggestions', {'n': n}), green),
            ]),
            const SizedBox(height: 10),
            Text(
              working ? m.t('agentWorking') : '${run?['briefing'] ?? m.t('agentTapToStart')}',
              maxLines: 4,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 15.5, height: 1.35),
            ),
          ]),
        ),
      ),
    );
  }
}

class AgentBadge extends StatelessWidget {
  const AgentBadge({super.key, this.size = 34});
  final double size;
  @override
  Widget build(BuildContext context) => Container(
        width: size,
        height: size,
        decoration: const BoxDecoration(shape: BoxShape.circle, gradient: LinearGradient(colors: [navy, cyan])),
        child: Icon(Icons.auto_awesome, color: Colors.white, size: size * .55),
      );
}

Future<void> showAgentInbox(BuildContext context, KhataModel m) =>
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => AgentInboxPage(m: m)));

class AgentInboxPage extends StatefulWidget {
  const AgentInboxPage({super.key, required this.m});
  final KhataModel m;
  @override
  State<AgentInboxPage> createState() => _AgentInboxPageState();
}

class _AgentInboxPageState extends State<AgentInboxPage> {
  KhataModel get m => widget.m;
  final _q = TextEditingController();
  bool _showSteps = false;

  @override
  void dispose() {
    _q.dispose();
    super.dispose();
  }

  String _toolWord(String tool) => m.t('tool_$tool');

  Future<void> _approve(Map<String, dynamic> a) async {
    if (a['kind'] == 'reminder' && a['wa_url'] != null) {
      await launchUrl(Uri.parse('${a['wa_url']}'), mode: LaunchMode.externalApplication);
    }
    final r = await m.decideAgent('${a['id']}', true);
    if (!mounted || r == null) return;
    if (a['kind'] == 'dispute') {
      final c = m.customers.firstWhere((c) => c['id'] == a['customer_id'], orElse: () => {'id': a['customer_id'], 'name': a['name']});
      unawaited(openCustomer(context, m, c));
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: m,
      builder: (context, _) {
        final run = m.agentRun;
        final steps = ((run?['trace'] as List?) ?? []).cast<Map>();
        final basic = run?['mode'] == 'basic';
        return Scaffold(
          appBar: AppBar(
            title: Row(children: [const AgentBadge(size: 28), const SizedBox(width: 10), Text(m.t('agentName'))]),
            actions: [
              IconButton(
                tooltip: m.t('agentRunAgain'),
                onPressed: m.agentWorking ? null : m.runAgentReview,
                icon: const Icon(Icons.refresh),
              ),
            ],
          ),
          body: ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 32), children: [
            // Briefing
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(gradient: const LinearGradient(colors: [navy, Color(0xFF0B4F8A)]), borderRadius: BorderRadius.circular(20)),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Expanded(
                    child: Text(m.agentWorking ? m.t('agentWorking') : '${run?['briefing'] ?? m.t('agentTapToStart')}',
                        style: const TextStyle(color: Colors.white, fontSize: 17, height: 1.4)),
                  ),
                  if (run != null && !m.agentWorking)
                    IconButton(
                      tooltip: m.t('listen'),
                      onPressed: () => unawaited(m.voice.say('${run['briefing']}', m.lang)),
                      icon: const Icon(Icons.volume_up, color: cyan),
                    ),
                ]),
                if (m.agentWorking) ...[
                  const SizedBox(height: 12),
                  const LinearProgressIndicator(color: cyan, backgroundColor: Colors.white24),
                ],
                if (run != null && !m.agentWorking) ...[
                  const SizedBox(height: 10),
                  Text(basic ? m.t('agentBasicMode') : m.t('agentChecked', {'n': steps.where((s) => s['tool'] != 'finish').length}),
                      style: const TextStyle(color: Colors.white70, fontSize: 13)),
                ],
              ]),
            ),
            // How the agent decided
            if (steps.isNotEmpty && !m.agentWorking) ...[
              TextButton.icon(
                onPressed: () => setState(() => _showSteps = !_showSteps),
                icon: Icon(_showSteps ? Icons.expand_less : Icons.psychology_alt_outlined),
                label: Text(m.t('agentHowDecided')),
              ),
              if (_showSteps)
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(14), border: Border.all(color: const Color(0xFFD7E1EC))),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    for (final s in steps)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 3),
                        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          SizedBox(width: 26, child: Text('${s['step']}.', style: const TextStyle(color: muted))),
                          Icon('${s['result']}'.contains('refused') ? Icons.block : Icons.check_circle_outline,
                              size: 16, color: '${s['result']}'.contains('refused') ? amber : green),
                          const SizedBox(width: 6),
                          Expanded(
                            child: Text(
                              _toolWord('${s['tool']}') +
                                  ((s['args'] as Map?)?['customer_id'] != null ? ' · ${_name((s['args'] as Map)['customer_id'])}' : '') +
                                  ('${s['result']}'.contains('refused') ? ' — ${m.t('agentFixed')}' : ''),
                              style: const TextStyle(fontSize: 13.5),
                            ),
                          ),
                        ]),
                      ),
                  ]),
                ),
            ],
            const SizedBox(height: 14),
            // Ask the agent
            TextField(
              controller: _q,
              textInputAction: TextInputAction.send,
              onSubmitted: (v) => m.askAgent(v),
              decoration: InputDecoration(
                hintText: m.t('agentAskHint'),
                prefixIcon: const Icon(Icons.auto_awesome, color: cyan),
                suffixIcon: IconButton(icon: const Icon(Icons.send), onPressed: () => m.askAgent(_q.text)),
              ),
            ),
            const SizedBox(height: 8),
            Wrap(spacing: 8, runSpacing: 8, children: [
              for (final k in ['agentQ1', 'agentQ2', 'agentQ3'])
                ActionChip(label: Text(m.t(k)), onPressed: () {
                  _q.text = m.t(k);
                  m.askAgent(m.t(k));
                }),
            ]),
            if (m.agentAsking) const Padding(padding: EdgeInsets.all(16), child: Center(child: CircularProgressIndicator())),
            if (m.agentAnswer != null && !m.agentAsking)
              Container(
                margin: const EdgeInsets.only(top: 12),
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(color: const Color(0xFFE6F6FD), borderRadius: BorderRadius.circular(16)),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(m.agentAnswer!, style: const TextStyle(fontSize: 16, height: 1.4)),
                  if (m.agentAnswerSteps.isNotEmpty) ...[
                    const SizedBox(height: 6),
                    Text(m.t('agentChecked', {'n': m.agentAnswerSteps.where((s) => s != 'finish').length}),
                        style: const TextStyle(color: muted, fontSize: 12.5)),
                  ],
                ]),
              ),
            const SizedBox(height: 20),
            // Suggestions
            Text(m.t('agentToApprove'), style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800)),
            const SizedBox(height: 4),
            Text(m.t('agentYouApprove'), style: const TextStyle(color: muted, fontSize: 13)),
            const SizedBox(height: 10),
            if (m.agentActions.isEmpty && !m.agentWorking)
              Padding(padding: const EdgeInsets.all(20), child: Center(child: Text(m.t('agentNothing'), style: const TextStyle(color: muted)))),
            for (final a in m.agentActions) ...[_action(a), const SizedBox(height: 10)],
          ]),
        );
      },
    );
  }

  String _name(dynamic id) => '${m.customers.firstWhere((c) => c['id'] == id, orElse: () => {'name': '#$id'})['name']}';

  Widget _action(Map<String, dynamic> a) {
    final (icon, color, title) = switch (a['kind']) {
      'reminder' => (Icons.send, green, m.t('agentKindReminder')),
      'credit_limit' => (Icons.block, red, a['limit'] == '₹0' ? m.t('agentKindPause') : m.t('agentKindLimit', {'amount': '${a['limit']}'})),
      _ => (Icons.forum_outlined, amber, m.t('agentKindDispute')),
    };
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Avatar('${a['name']}', size: 40),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('${a['name']}', style: const TextStyle(fontSize: 16.5, fontWeight: FontWeight.w700)),
                Row(children: [
                  Icon(icon, size: 15, color: color),
                  const SizedBox(width: 4),
                  Flexible(child: Text(title, style: TextStyle(color: color, fontWeight: FontWeight.w600))),
                ]),
              ]),
            ),
            if (a['due'] != null) Text('${a['due']}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
          ]),
          const SizedBox(height: 8),
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Icon(Icons.auto_awesome, size: 15, color: cyan),
            const SizedBox(width: 6),
            Expanded(child: Text('${a['reason']}', style: const TextStyle(color: ink, fontSize: 13.5))),
          ]),
          if (a['kind'] == 'reminder') ...[
            const SizedBox(height: 8),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: page, borderRadius: BorderRadius.circular(12)),
              child: Text('${a['message']}'),
            ),
          ],
          const SizedBox(height: 10),
          Row(children: [
            Expanded(child: OutlinedButton(onPressed: () => m.decideAgent('${a['id']}', false), child: Text(m.t('skipToday')))),
            const SizedBox(width: 10),
            Expanded(
              flex: 2,
              child: FilledButton.icon(
                style: FilledButton.styleFrom(backgroundColor: a['kind'] == 'credit_limit' ? red : green),
                onPressed: () => _approve(a),
                icon: Icon(a['kind'] == 'reminder' ? Icons.send : a['kind'] == 'dispute' ? Icons.open_in_new : Icons.check),
                label: Text(a['kind'] == 'reminder'
                    ? m.t('sendWhatsApp')
                    : a['kind'] == 'dispute'
                        ? m.t('agentOpenCustomer')
                        : m.t('agentApply')),
              ),
            ),
          ]),
        ]),
      ),
    );
  }
}
