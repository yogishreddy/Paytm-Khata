import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';

import 'api.dart';
import 'strings.dart';
import 'voice.dart';

const navy = Color(0xFF002970);
const cyan = Color(0xFF00BAF2);

void main() => runApp(KhataApp(api: KhataApi()));

class KhataApp extends StatelessWidget {
  const KhataApp({super.key, required this.api});
  final KhataApi api;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Khata Voice',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: navy, primary: navy, secondary: cyan),
        scaffoldBackgroundColor: const Color(0xFFF3F7FC),
        cardTheme: const CardThemeData(margin: EdgeInsets.fromLTRB(12, 6, 12, 6)),
      ),
      home: Gate(api: api),
    );
  }
}

/// Decides between the login screen and the console.
class Gate extends StatefulWidget {
  const Gate({super.key, required this.api});
  final KhataApi api;
  @override
  State<Gate> createState() => _GateState();
}

class _GateState extends State<Gate> {
  bool? _authed;
  String? _error;

  @override
  void initState() {
    super.initState();
    _check();
  }

  Future<void> _check() async {
    setState(() => _error = null);
    try {
      await widget.api.restore();
      final ok = await widget.api.isAuthenticated();
      if (mounted) setState(() => _authed = ok);
    } catch (e) {
      if (mounted) setState(() => _error = 'Cannot reach the server. Check your internet.\n$e');
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_error != null) {
      return Scaffold(
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Text(_error!, textAlign: TextAlign.center),
              const SizedBox(height: 16),
              FilledButton(onPressed: _check, child: const Text('Retry')),
            ]),
          ),
        ),
      );
    }
    if (_authed == null) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    if (!_authed!) return LoginScreen(api: widget.api, onDone: () => setState(() => _authed = true));
    return HomeScreen(api: widget.api, onLoggedOut: () => setState(() => _authed = false));
  }
}

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, required this.api, required this.onDone});
  final KhataApi api;
  final VoidCallback onDone;
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _code = TextEditingController();
  String _lang = 'en';
  String? _error;
  bool _busy = false;

  String t(String k) => strings[_lang]![k] ?? k;

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.api.login(_code.text.trim());
      widget.onDone();
    } on ApiException catch (e) {
      setState(() => _error = e.unauthorized ? t('passcodeInvalid') : e.message);
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              const Brand(),
              const SizedBox(height: 32),
              LangPicker(value: _lang, onChanged: (v) => setState(() => _lang = v)),
              const SizedBox(height: 16),
              Text(t('passcodeTitle'), style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 12),
              TextField(
                controller: _code,
                obscureText: true,
                autofocus: true,
                onSubmitted: (_) => _submit(),
                decoration: InputDecoration(border: const OutlineInputBorder(), errorText: _error),
              ),
              const SizedBox(height: 12),
              FilledButton(onPressed: _busy ? null : _submit, child: Text(t('passcodeSubmit'))),
            ]),
          ),
        ),
      ),
    );
  }
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.api, required this.onLoggedOut});
  final KhataApi api;
  final VoidCallback onLoggedOut;
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  KhataApi get api => widget.api;
  late final VoiceController voice = VoiceController(api)..addListener(_redraw);
  final _q = TextEditingController();
  final _phone = TextEditingController();
  bool _agree = false;

  String lang = 'en';
  Map<String, dynamic>? st;
  int cid = 0;
  int after = -1;
  String heard = '';
  String answer = '';
  Map<String, dynamic> reply = {};
  bool busy = false;
  String? _draftKey;
  StreamSubscription<void>? _events;
  Timer? _poll;

  String t(String k) => strings[lang]![k] ?? k;
  void _redraw() => mounted ? setState(() {}) : null;

  @override
  void initState() {
    super.initState();
    _start();
  }

  Future<void> _start() async {
    try {
      final h = await api.health();
      voice.configure(serverVoice: h['sarvam'] == true);
    } catch (_) {}
    await refresh();
    _listen();
    // Backup in case the live stream drops on a mobile network.
    _poll = Timer.periodic(const Duration(seconds: 15), (_) => refresh());
  }

  void _listen() {
    _events?.cancel();
    _events = api.events().listen((_) => refresh(), onError: (_) => _retryListen(), onDone: _retryListen);
  }

  void _retryListen() {
    if (!mounted) return;
    Future<void>.delayed(const Duration(seconds: 3), () => mounted ? _listen() : null);
  }

  @override
  void dispose() {
    _events?.cancel();
    _poll?.cancel();
    voice.dispose();
    super.dispose();
  }

  Future<void> refresh() async {
    try {
      final s = await api.state(cid: cid, after: after, lang: lang);
      final audit = (s['audit'] as List?) ?? [];
      final notices = ((s['notices'] as List?) ?? []).cast<String>();
      if (!mounted) return;
      setState(() {
        st = s;
        cid = (s['balance']?['customer_id'] as int?) ?? cid;
        if (audit.isNotEmpty) after = audit.first['id'] as int;
      });
      for (final n in notices) {
        _toast(n);
        unawaited(voice.say(n, lang));
      }
    } on ApiException catch (e) {
      if (e.unauthorized) await _loggedOut();
    } catch (_) {}
  }

  Future<void> _loggedOut() async {
    await api.logout();
    widget.onLoggedOut();
  }

  void _toast(String m) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));
  }

  Future<void> run(String action, {Map<String, dynamic>? data, bool speak = true}) async {
    if (busy) return;
    setState(() => busy = true);
    await voice.silence();
    try {
      final r = await api.owner(action, cid: cid == 0 ? null : cid, lang: lang, data: data);
      _show(r, speak: speak);
    } on ApiException catch (e) {
      if (e.unauthorized) return _loggedOut();
      setState(() => answer = e.message);
    } on TimeoutException {
      setState(() => answer = t('timeoutErr'));
    } catch (e) {
      setState(() => answer = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
      await refresh();
    }
  }

  void _show(Map<String, dynamic> r, {bool speak = true}) {
    setState(() {
      reply = r;
      if (r['customer_id'] is int) cid = r['customer_id'] as int;
      answer = (r['say'] ?? '').toString();
    });
    if (speak) unawaited(voice.say(answer, lang));
  }

  void ask(String q) {
    q = q.trim();
    if (q.isEmpty) return;
    _q.clear();
    setState(() {
      heard = q;
      answer = t('checkingLedger');
    });
    run('ask', data: {'q': q});
  }

  Future<void> _micDown() async {
    final err = await voice.start(lang);
    if (err != null) _toast(err);
  }

  Future<void> _micUp() async {
    if (!voice.listening) return;
    setState(() => answer = t('checkingLedger'));
    final turn = await voice.stop(lang);
    if (turn.error != null) {
      setState(() => answer = turn.error!);
      return;
    }
    setState(() => heard = turn.transcript);
    if (turn.result != null) {
      // Server already ran the request and is playing its spoken reply.
      _show(turn.result!, speak: false);
      await refresh();
    } else if (turn.transcript.isNotEmpty) {
      ask(turn.transcript);
    } else {
      setState(() => answer = '');
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = st;
    return Scaffold(
      appBar: AppBar(
        backgroundColor: Colors.white,
        title: const Brand(small: true),
        actions: [
          if ((s?['awaiting_count'] ?? 0) > 0)
            Padding(
              padding: const EdgeInsets.only(right: 4),
              child: Chip(label: Text('${s!['awaiting_count']}'), avatar: const Icon(Icons.hourglass_top, size: 16)),
            ),
          IconButton(tooltip: t('auditLog'), icon: const Icon(Icons.history), onPressed: s == null ? null : _auditLog),
          PopupMenuButton<String>(
            onSelected: (v) => v == 'logout' ? _loggedOut() : null,
            itemBuilder: (_) => const [PopupMenuItem(value: 'logout', child: Text('Log out'))],
          ),
        ],
      ),
      body: s == null
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: refresh,
              child: ListView(padding: const EdgeInsets.only(bottom: 24), children: [
                _soundbox(),
                if (answer.isNotEmpty) _answerCard(),
                if (s['pending'] != null) _draftCard(s['pending'] as Map<String, dynamic>),
                for (final m in (s['messages'] as List)) _messageCard(m as Map<String, dynamic>),
                _passbook(s),
                const Padding(
                  padding: EdgeInsets.all(16),
                  child: Text(
                    'Hackathon prototype, not an official Paytm product. Shop-owner records only. '
                    'Customers can STOP updates or ask the shop for their data.',
                    style: TextStyle(fontSize: 12, color: Colors.black54),
                  ),
                ),
              ]),
            ),
    );
  }

  Widget _soundbox() {
    final server = voice.tier == VoiceTier.server;
    final status = voice.listening ? 'LISTENING' : busy ? 'THINKING' : voice.speaking ? 'SPEAKING' : 'IDLE';
    return Card(
      color: const Color(0xFF032F68),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(children: [
          Row(children: [
            Icon(Icons.circle, size: 10, color: server ? const Color(0xFF41E9AE) : const Color(0xFFFFC25A)),
            const SizedBox(width: 6),
            Text(server ? 'Sarvam voice' : 'Phone voice', style: const TextStyle(color: Colors.white70)),
            const Spacer(),
            LangPicker(value: lang, dark: true, onChanged: (v) => setState(() => lang = v)),
          ]),
          const SizedBox(height: 18),
          Text(status, style: const TextStyle(color: Colors.white54, letterSpacing: 1.2, fontSize: 12)),
          const SizedBox(height: 10),
          Listener(
            onPointerDown: (_) => _micDown(),
            onPointerUp: (_) => _micUp(),
            onPointerCancel: (_) => _micUp(),
            child: AnimatedContainer(
              duration: const Duration(milliseconds: 150),
              padding: const EdgeInsets.symmetric(horizontal: 34, vertical: 16),
              decoration: BoxDecoration(
                color: voice.listening ? const Color(0xFF5CF0C3) : cyan,
                borderRadius: BorderRadius.circular(40),
              ),
              child: Row(mainAxisSize: MainAxisSize.min, children: [
                const Icon(Icons.mic, color: navy),
                const SizedBox(width: 8),
                Text(t('holdToTalk'), style: const TextStyle(color: navy, fontSize: 17, fontWeight: FontWeight.w600)),
              ]),
            ),
          ),
          if (heard.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Text(heard, style: const TextStyle(color: Color(0xFFD4E6FC))),
            ),
          const SizedBox(height: 14),
          TextField(
            controller: _q,
            onSubmitted: ask,
            style: const TextStyle(color: Colors.white),
            decoration: InputDecoration(
              hintText: t('askPlaceholder'),
              hintStyle: const TextStyle(color: Colors.white54),
              filled: true,
              fillColor: Colors.white10,
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(14)),
              suffixIcon: IconButton(icon: const Icon(Icons.send, color: Colors.white), onPressed: () => ask(_q.text)),
            ),
          ),
          const SizedBox(height: 10),
          Wrap(spacing: 8, runSpacing: 4, children: [
            _chip(t('checkBalance'), () => run('balance')),
            _chip(t('creditRisk'), () => run('risk')),
            _chip(t('todaysTotals'), () => ask(t('todaysQuery'))),
            _chip(t('addCustomerBtn'), _addCustomer),
            _chip(t('addCreditBtn'), _addCredit),
          ]),
        ]),
      ),
    );
  }

  Widget _chip(String label, VoidCallback onTap) =>
      ActionChip(label: Text(label, style: const TextStyle(fontSize: 13)), onPressed: busy ? null : onTap);

  Widget _answerCard() {
    final choices = (reply['choices'] as List?) ?? [];
    final ranks = (reply['ranks'] as List?) ?? [];
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            const Icon(Icons.auto_awesome, color: cyan),
            const SizedBox(width: 6),
            const Text('Khata Voice', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
            const Spacer(),
            IconButton(icon: const Icon(Icons.volume_up), onPressed: () => voice.say(answer, lang)),
          ]),
          Text(answer, style: const TextStyle(fontSize: 17, height: 1.5)),
          if (choices.isNotEmpty || reply['duplicate_customer'] != null || reply['ask_add_customer'] != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Wrap(spacing: 8, children: [
                for (final c in choices) OutlinedButton(onPressed: () => ask(c['name'] as String), child: Text(c['name'] as String)),
                if (reply['duplicate_customer'] != null)
                  OutlinedButton(onPressed: () => ask('add new'), child: Text('Add as new: ${reply['duplicate_customer']}')),
                if (reply['ask_add_customer'] != null)
                  OutlinedButton(onPressed: () => ask('yes'), child: Text('Add ${reply['ask_add_customer']}')),
              ]),
            ),
          for (final r in ranks) _riskRow(r as Map<String, dynamic>),
          if (ranks.isNotEmpty)
            Text('${t('advisoryLabel')}: you decide.', style: const TextStyle(fontSize: 12, color: Colors.black54)),
        ]),
      ),
    );
  }

  Widget _riskRow(Map<String, dynamic> r) => ListTile(
        contentPadding: EdgeInsets.zero,
        title: Text('${r['name']} · ${r['score']}/100 · ${_riskLabel(r['label'] as String?)}'),
        subtitle: Text(((r['reasons'] as List?) ?? []).join(' · ')),
      );

  String _riskLabel(String? l) => l == 'Pause new credit' ? t('riskPause') : l == 'Watch' ? t('riskWatch') : t('riskOk');

  Widget _draftCard(Map<String, dynamic> d) {
    final key = '${d['pending_id']}';
    if (_draftKey != key) {
      _draftKey = key;
      _phone.text = (d['phone'] ?? '').toString();
      _agree = false;
    }
    final isCustomer = d['kind'] == 'customer';
    return Card(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16), side: const BorderSide(color: Color(0xFFFFCA72))),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(t(isCustomer ? 'reviewNewCustomer' : 'reviewBeforeSaving'), style: const TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          Text((d['say'] ?? '').toString()),
          if (d['need_consent'] == true) ...[
            const SizedBox(height: 8),
            TextField(
              controller: _phone,
              keyboardType: TextInputType.phone,
              decoration: InputDecoration(labelText: t(isCustomer ? 'phoneOptional' : 'phoneRequired')),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _agree,
              onChanged: (v) => setState(() => _agree = v ?? false),
              title: Text(t('consentAgree')),
            ),
          ],
          Row(mainAxisAlignment: MainAxisAlignment.end, children: [
            TextButton(onPressed: busy ? null : () => run('cancel'), child: Text(t('cancel'))),
            const SizedBox(width: 8),
            FilledButton(
              onPressed: busy
                  ? null
                  : () => run('save', data: {'pending_id': d['pending_id'], 'phone': _phone.text, 'agree': _agree}),
              child: Text(t('yesConfirm')),
            ),
          ]),
        ]),
      ),
    );
  }

  Widget _messageCard(Map<String, dynamic> m) {
    final url = m['url'] as String;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('${t('confirmationCard')} · ${m['name']}', style: const TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 6),
          Text((m['body'] ?? '').toString()),
          const SizedBox(height: 8),
          Wrap(spacing: 8, runSpacing: 4, children: [
            FilledButton.icon(
              icon: const Icon(Icons.chat),
              label: Text(t('sendWhatsApp')),
              onPressed: () => launchUrl(Uri.parse(m['wa_url'] as String), mode: LaunchMode.externalApplication),
            ),
            OutlinedButton.icon(
              icon: const Icon(Icons.copy),
              label: Text(t('copyLink')),
              onPressed: () {
                Clipboard.setData(ClipboardData(text: url));
                _toast(url);
              },
            ),
            IconButton(icon: const Icon(Icons.share), onPressed: () => SharePlus.instance.share(ShareParams(text: url))),
          ]),
        ]),
      ),
    );
  }

  Widget _passbook(Map<String, dynamic> s) {
    final customers = (s['customers'] as List).cast<Map<String, dynamic>>();
    final b = (s['balance'] as Map?)?.cast<String, dynamic>() ?? {};
    final risk = (s['selected_risk'] as Map?)?.cast<String, dynamic>();
    final rows = (s['rows'] as List).cast<Map<String, dynamic>>();
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Row(children: [
            const Icon(Icons.menu_book, color: Color(0xFF0078BD)),
            const SizedBox(width: 6),
            Text(t('passbook'), style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700)),
            const Spacer(),
            TextButton.icon(icon: const Icon(Icons.qr_code), label: Text(t('simulateQr')), onPressed: () => _amount(t('simulateQr'), 'qr')),
          ]),
          DropdownButton<int>(
            isExpanded: true,
            value: customers.any((c) => c['id'] == cid) ? cid : null,
            items: [for (final c in customers) DropdownMenuItem(value: c['id'] as int, child: Text(c['name'] as String))],
            onChanged: (v) {
              if (v == null) return;
              setState(() => cid = v);
              refresh();
            },
          ),
          if (risk != null)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: Text(
                '${_riskLabel(risk['label'] as String?)} · ${((risk['reasons'] as List?) ?? []).firstOrNull ?? ''} (${t('advisoryLabel')})',
                style: const TextStyle(fontSize: 13, color: Color(0xFFAD3044)),
              ),
            ),
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(color: const Color(0xFFEDF7FF), borderRadius: BorderRadius.circular(14)),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(t('recordedBalance'), style: const TextStyle(fontWeight: FontWeight.w600, color: Colors.black54)),
              Text('${b['total'] ?? '₹0'}', style: const TextStyle(fontSize: 32, fontWeight: FontWeight.w700)),
              Row(children: [
                _split(t('confirmed'), b['confirmed']),
                _split(t('unconfirmed'), b['unconfirmed']),
                _split(t('disputed'), b['disputed']),
              ]),
            ]),
          ),
          const SizedBox(height: 8),
          if (rows.isEmpty) Text(t('noMatchingEntries')),
          for (final r in rows) _entry(r),
        ]),
      ),
    );
  }

  Widget _split(String label, Object? v) => Expanded(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(label, style: const TextStyle(fontSize: 12, color: Colors.black54)),
          Text('${v ?? '₹0'}', style: const TextStyle(fontWeight: FontWeight.w600)),
        ]),
      );

  static const _statusKey = {
    'CONFIRMED': 'confirmed',
    'PENDING_CONFIRMATION': 'pending',
    'UNCONFIRMED': 'unconfirmed',
    'DISPUTED': 'disputed',
    'VERIFIED_BY_PAYMENT': 'verifiedByPayment',
    'VOID': 'void',
    'SUPERSEDED': 'superseded',
  };

  static const _statusColor = {
    'CONFIRMED': Color(0xFF087255),
    'PENDING_CONFIRMATION': Color(0xFF925700),
    'UNCONFIRMED': Color(0xFF925700),
    'DISPUTED': Color(0xFFAD3044),
    'VERIFIED_BY_PAYMENT': Color(0xFF0966A1),
  };

  Widget _entry(Map<String, dynamic> r) {
    final status = r['status'] as String;
    final paid = r['type'] == 'payment';
    final old = status == 'VOID' || status == 'SUPERSEDED';
    final id = r['id'] as int;
    return ListTile(
      contentPadding: EdgeInsets.zero,
      leading: CircleAvatar(
        backgroundColor: paid ? const Color(0xFFE3F8F2) : const Color(0xFFFFF2E5),
        child: Icon(paid ? Icons.south_west : Icons.north_east, color: paid ? const Color(0xFF008961) : const Color(0xFFB56421)),
      ),
      title: Text(t(paid ? 'payment' : 'credit')),
      subtitle: Text('${r['date']} · v${r['version']} · ${t(_statusKey[status] ?? status)}',
          style: TextStyle(color: _statusColor[status] ?? Colors.black54)),
      trailing: Row(mainAxisSize: MainAxisSize.min, children: [
        Text('${paid ? '−' : '+'}${r['amount']}',
            style: TextStyle(fontWeight: FontWeight.w600, decoration: old ? TextDecoration.lineThrough : null)),
        if (!old)
          PopupMenuButton<String>(
            onSelected: (v) {
              if (v == 'correct') {
                _amount(t('correctAmount'), 'correct', eid: id);
              } else {
                run(v, data: {'eid': id});
              }
            },
            itemBuilder: (_) => [
              if (status == 'DISPUTED') PopupMenuItem(value: 'correct', child: Text(t('correctAmount'))),
              if (status == 'UNCONFIRMED' || status == 'PENDING_CONFIRMATION')
                PopupMenuItem(value: 'resend', child: Text(t('resend'))),
              PopupMenuItem(value: 'void', child: Text(t('voidEntry'))),
            ],
          ),
      ]),
    );
  }

  Future<String?> _prompt(String title, String hint, {TextInputType type = TextInputType.text}) {
    final c = TextEditingController();
    return showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: TextField(controller: c, autofocus: true, keyboardType: type, decoration: InputDecoration(hintText: hint)),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: Text(t('cancel'))),
          FilledButton(onPressed: () => Navigator.pop(ctx, c.text.trim()), child: Text(t('reviewBtn'))),
        ],
      ),
    );
  }

  Future<void> _amount(String title, String action, {int? eid}) async {
    final v = await _prompt(title, t('amountPlaceholder'), type: const TextInputType.numberWithOptions(decimal: true));
    if (v == null || v.isEmpty) return;
    await run(action, data: {'amount': v, 'eid': ?eid});
  }

  Future<void> _addCustomer() async {
    final n = await _prompt(t('addCustomerBtn'), t('customerNameLabel'));
    if (n == null || n.isEmpty) return;
    final p = await _prompt(t('addCustomerBtn'), t('phoneOptional'), type: TextInputType.phone);
    ask('Add new customer $n${(p ?? '').isNotEmpty ? ', phone $p' : ''}');
  }

  Future<void> _addCredit() async {
    final name = st?['balance']?['name'];
    if (name == null) return;
    final v = await _prompt('${t('addCreditBtn')} · $name', t('amountPlaceholder'),
        type: const TextInputType.numberWithOptions(decimal: true));
    if (v == null || v.isEmpty) return;
    ask('$name took $v on credit');
  }

  void _auditLog() {
    final audit = (st!['audit'] as List).cast<Map<String, dynamic>>();
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (_) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: .7,
        builder: (_, sc) => ListView(controller: sc, padding: const EdgeInsets.all(16), children: [
          Text(t('auditLog'), style: Theme.of(context).textTheme.titleLarge),
          for (final a in audit)
            ListTile(
              contentPadding: EdgeInsets.zero,
              title: Text('${a['event']} ${a['entry_id'] != null ? '#${a['entry_id']}' : ''} ${a['name'] ?? ''}',
                  style: TextStyle(color: a['event'] == 'BLOCKED' ? const Color(0xFFAD3044) : null)),
              subtitle: Text(
                  '${DateTime.fromMillisecondsSinceEpoch(((a['ts'] as num) * 1000).round())} · ${a['actor']}${(a['detail'] ?? '').toString().isNotEmpty ? '\n${a['detail']}' : ''}'),
            ),
        ]),
      ),
    );
  }
}

class Brand extends StatelessWidget {
  const Brand({super.key, this.small = false});
  final bool small;
  @override
  Widget build(BuildContext context) {
    final size = small ? 24.0 : 40.0;
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Text('pay', style: TextStyle(fontSize: size, fontWeight: FontWeight.w900, color: navy, letterSpacing: -1.5)),
      Text('tm', style: TextStyle(fontSize: size, fontWeight: FontWeight.w900, color: cyan, letterSpacing: -1.5)),
      const SizedBox(width: 10),
      Text('Khata Voice', style: TextStyle(fontSize: size * .55, fontWeight: FontWeight.w600, color: navy)),
    ]);
  }
}

class LangPicker extends StatelessWidget {
  const LangPicker({super.key, required this.value, required this.onChanged, this.dark = false});
  final String value;
  final ValueChanged<String> onChanged;
  final bool dark;
  @override
  Widget build(BuildContext context) {
    return SegmentedButton<String>(
      showSelectedIcon: false,
      style: dark
          ? SegmentedButton.styleFrom(foregroundColor: Colors.white, selectedForegroundColor: navy, selectedBackgroundColor: cyan)
          : null,
      segments: const [
        ButtonSegment(value: 'te', label: Text('తెలుగు')),
        ButtonSegment(value: 'hi', label: Text('हिन्दी')),
        ButtonSegment(value: 'en', label: Text('EN')),
      ],
      selected: {value},
      onSelectionChanged: (s) => onChanged(s.first),
    );
  }
}
