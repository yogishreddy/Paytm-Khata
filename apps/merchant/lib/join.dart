import 'package:material_ui/material_ui.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:share_plus/share_plus.dart';

import 'model.dart';
import 'ui.dart';

/// Full-screen QR for the counter: the customer scans it, fills name, number
/// and consent on their own phone, and the owner approves.
Future<void> showJoinQr(BuildContext context, KhataModel m) {
  return Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => JoinQrPage(m: m)));
}

class JoinQrPage extends StatefulWidget {
  const JoinQrPage({super.key, required this.m});
  final KhataModel m;
  @override
  State<JoinQrPage> createState() => _JoinQrPageState();
}

class _JoinQrPageState extends State<JoinQrPage> {
  KhataModel get m => widget.m;
  late final Future<String?> url = m.loadJoinUrl();

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: m,
      builder: (context, _) => Scaffold(
        appBar: AppBar(title: Text(m.t('newCustomerQr'))),
        body: FutureBuilder<String?>(
          future: url,
          builder: (context, snap) {
            if (snap.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
            final link = snap.data;
            if (link == null) return Center(child: Text(m.t('offline')));
            return ListView(padding: const EdgeInsets.all(20), children: [
              Text(m.t('scanToJoin'), textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              Text(m.t('scanSteps'), textAlign: TextAlign.center, style: const TextStyle(color: muted)),
              const SizedBox(height: 18),
              Center(
                child: Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(24), border: Border.all(color: const Color(0xFFD7E1EC))),
                  child: Column(children: [
                    QrImageView(data: link, size: 240, eyeStyle: const QrEyeStyle(eyeShape: QrEyeShape.square, color: navy),
                        dataModuleStyle: const QrDataModuleStyle(dataModuleShape: QrDataModuleShape.square, color: navy)),
                    const SizedBox(height: 8),
                    Text('${m.state?['shop'] ?? ''}', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
                  ]),
                ),
              ),
              const SizedBox(height: 16),
              OutlinedButton.icon(
                onPressed: () => SharePlus.instance.share(ShareParams(text: '${m.t('joinShareText')} $link')),
                icon: const Icon(Icons.share),
                label: Text(m.t('shareLink')),
              ),
              const SizedBox(height: 24),
              JoinRequests(m: m),
            ]);
          },
        ),
      ),
    );
  }
}

/// Pending sign-ups with big Add / Decline buttons.
class JoinRequests extends StatelessWidget {
  const JoinRequests({super.key, required this.m});
  final KhataModel m;

  @override
  Widget build(BuildContext context) {
    final list = m.joinRequests;
    if (list.isEmpty) {
      return Row(mainAxisAlignment: MainAxisAlignment.center, children: [
        const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)),
        const SizedBox(width: 10),
        Text(m.t('waitingForScan'), style: const TextStyle(color: muted)),
      ]);
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(m.t('newRequests', {'n': list.length}), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
      const SizedBox(height: 8),
      for (final j in list)
        Card(
          margin: const EdgeInsets.only(bottom: 10),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Avatar('${j['name']}', size: 42),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('${j['name']}', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
                    Text(_maskPhone('${j['phone']}'), style: const TextStyle(color: muted)),
                  ]),
                ),
                Pill('✓ ${m.t('consentGiven')}', green),
              ]),
              const SizedBox(height: 12),
              Row(children: [
                Expanded(
                  child: OutlinedButton(
                    onPressed: m.busy ? null : () => m.rejectJoin('${j['id']}'),
                    child: Text(m.t('decline')),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  flex: 2,
                  child: FilledButton.icon(
                    style: FilledButton.styleFrom(backgroundColor: green),
                    onPressed: m.busy ? null : () => m.approveJoin('${j['id']}'),
                    icon: const Icon(Icons.person_add_alt_1),
                    label: Text(m.t('addToKhata')),
                  ),
                ),
              ]),
            ]),
          ),
        ),
    ]);
  }
}

String _maskPhone(String p) => p.length >= 10 ? '${p.substring(0, 2)}••••••${p.substring(p.length - 2)}' : p;
