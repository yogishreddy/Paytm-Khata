import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';

import 'model.dart';
import 'ui.dart';

/// Entries the customer still has to confirm, each with one big WhatsApp button.
class WaitingPage extends StatelessWidget {
  const WaitingPage({super.key, required this.m});
  final KhataModel m;

  @override
  Widget build(BuildContext context) {
    final tt = Theme.of(context).textTheme;
    final list = m.waiting;
    return RefreshIndicator(
      onRefresh: m.refresh,
      child: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 32), children: [
        if (list.isEmpty) ...[
          const SizedBox(height: 80),
          const Icon(Icons.task_alt, size: 72, color: green),
          const SizedBox(height: 16),
          Text(m.t('nothingWaiting'), textAlign: TextAlign.center, style: tt.titleMedium),
        ] else ...[
          Text(m.t('waitingHelp'), style: tt.bodySmall?.copyWith(fontSize: 15)),
          const SizedBox(height: 12),
          for (final w in list) _card(context, w, tt),
        ],
      ]),
    );
  }

  Widget _card(BuildContext context, Map<String, dynamic> w, TextTheme tt) {
    final url = w['url'] as String;
    final credit = w['type'] == 'credit';
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Row(children: [
              Avatar('${w['name']}'),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('${w['name']}', style: tt.titleMedium),
                  Text('${m.t(credit ? 'credit' : 'payment')} · ${w['date']}', style: tt.bodySmall),
                ]),
              ),
              Text('${w['amount']}', style: tt.titleLarge),
            ]),
            const SizedBox(height: 14),
            FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: const Color(0xFF128C4A)),
              icon: const Icon(Icons.chat),
              label: Text(m.t('sendWhatsApp')),
              onPressed: () => launchUrl(Uri.parse(w['wa_url'] as String), mode: LaunchMode.externalApplication),
            ),
            const SizedBox(height: 8),
            Row(children: [
              Expanded(
                child: OutlinedButton.icon(
                  icon: const Icon(Icons.copy, size: 20),
                  label: Text(m.t('copyLink')),
                  onPressed: () {
                    Clipboard.setData(ClipboardData(text: url));
                    m.notices.add(m.t('linkCopied'));
                  },
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: OutlinedButton.icon(
                  icon: const Icon(Icons.share, size: 20),
                  label: Text(m.t('share')),
                  onPressed: () => SharePlus.instance.share(ShareParams(text: url)),
                ),
              ),
            ]),
          ]),
        ),
      ),
    );
  }
}
