import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import 'api.dart';
import 'strings_app.dart';
import 'voice.dart';

/// App state shared by every screen: the ledger snapshot, the last reply,
/// the entry waiting for review, and the voice controller.
class KhataModel extends ChangeNotifier {
  KhataModel(this.api) : voice = VoiceController(api) {
    voice.addListener(notifyListeners);
  }

  final KhataApi api;
  final VoiceController voice;

  String lang = 'en';
  Map<String, dynamic>? state;
  int cid = 0;
  int _after = -1;
  bool busy = false;
  bool offline = false;
  bool loggedOut = false;

  String heard = '';
  String answer = '';
  Map<String, dynamic> reply = {};

  /// Messages to show briefly (customer confirmed, link copied, errors).
  final notices = StreamController<String>.broadcast();

  StreamSubscription<void>? _events;
  Timer? _poll;
  bool _disposed = false;

  String t(String key, [Map<String, Object>? args]) => tr(lang, key, args);

  List<Map<String, dynamic>> get customers =>
      ((state?['customers'] as List?) ?? []).cast<Map<String, dynamic>>();
  List<Map<String, dynamic>> get waiting =>
      ((state?['messages'] as List?) ?? []).cast<Map<String, dynamic>>();
  Map<String, dynamic>? get pending => (state?['pending'] as Map?)?.cast<String, dynamic>();
  Map<String, dynamic> get balance => (state?['balance'] as Map?)?.cast<String, dynamic>() ?? {};
  List<Map<String, dynamic>> get rows => ((state?['rows'] as List?) ?? []).cast<Map<String, dynamic>>();
  Map<String, dynamic>? get risk => (state?['selected_risk'] as Map?)?.cast<String, dynamic>();
  List<Map<String, dynamic>> get joinRequests =>
      ((state?['join_requests'] as List?) ?? []).cast<Map<String, dynamic>>();
  List<Map<String, dynamic>> riskList = [];
  String? joinUrl;

  Future<void> loadRisk() async {
    try {
      final r = await api.risk();
      riskList = ((r['customers'] as List?) ?? []).cast<Map<String, dynamic>>();
      if (!_disposed) notifyListeners();
    } catch (_) {}
  }

  Future<String?> loadJoinUrl() async {
    try {
      joinUrl ??= (await api.joinLink())['url'] as String?;
    } catch (_) {}
    return joinUrl;
  }

  Map<String, dynamic>? collections;

  // ---- Khata Agent --------------------------------------------------------
  Map<String, dynamic>? agent;
  bool agentWorking = false;
  String? agentAnswer;
  List<String> agentAnswerSteps = [];
  bool agentAsking = false;

  List<Map<String, dynamic>> get agentActions => ((agent?['actions'] as List?) ?? []).cast<Map<String, dynamic>>();
  Map<String, dynamic>? get agentRun => (agent?['run'] as Map?)?.cast<String, dynamic>();

  /// Loads the inbox; starts a fresh review if there is none or it is old.
  Future<void> loadAgent({bool autoReview = true}) async {
    try {
      agent = await api.agentInbox();
      if (!_disposed) notifyListeners();
      final at = (agentRun?['at'] as num?)?.toDouble() ?? 0;
      final ageH = (DateTime.now().millisecondsSinceEpoch / 1000 - at) / 3600;
      if (autoReview && (agentRun == null || ageH > 6)) unawaited(runAgentReview());
    } catch (_) {}
  }

  Future<void> runAgentReview() async {
    if (agentWorking) return;
    agentWorking = true;
    notifyListeners();
    try {
      agent = await api.agentReview(lang);
    } catch (_) {
      notices.add(t('agentBusy'));
    } finally {
      agentWorking = false;
      if (!_disposed) notifyListeners();
    }
  }

  /// Owner decision on one suggestion. Returns the server reply (or null on error).
  Future<Map<String, dynamic>?> decideAgent(String id, bool approve) async {
    try {
      final r = await api.owner('agent_action', lang: lang, data: {'id': id, 'approve': approve});
      agent = await api.agentInbox();
      notifyListeners();
      unawaited(refresh());
      return r;
    } on ApiException catch (e) {
      notices.add(e.message);
    } catch (_) {
      notices.add(t('offline'));
    }
    return null;
  }

  Future<void> askAgent(String q) async {
    if (q.trim().isEmpty || agentAsking) return;
    agentAsking = true;
    agentAnswer = null;
    notifyListeners();
    try {
      final r = await api.agentAsk(q.trim(), lang);
      agentAnswer = '${r['answer'] ?? ''}';
      agentAnswerSteps = [for (final s in (r['trace'] as List? ?? [])) '${(s as Map)['tool']}'];
      unawaited(voice.say(agentAnswer!, lang));
    } catch (_) {
      agentAnswer = t('agentBusy');
    } finally {
      agentAsking = false;
      if (!_disposed) notifyListeners();
    }
  }

  Future<void> loadCollections() async {
    try {
      collections = await api.collections(lang);
      if (!_disposed) notifyListeners();
    } catch (_) {}
  }

  /// Records that a reminder went out. Returns an error message, or null.
  Future<String?> markReminded(int customerId, String tone) async {
    try {
      await api.owner('reminder_sent', lang: lang, data: {'cid': customerId, 'tone': tone});
      unawaited(loadCollections());
      return null;
    } on ApiException catch (e) {
      return e.message;
    } catch (_) {
      return t('offline');
    }
  }

  Future<void> approveJoin(String rid) => run('approve_join', data: {'rid': rid});
  Future<void> rejectJoin(String rid) => run('reject_join', data: {'rid': rid}, speak: false);

  List<Map<String, dynamic>> get history => ((state?['audit'] as List?) ?? []).cast<Map<String, dynamic>>();

  Future<void> start() async {
    lang = await api.readPref('lang') ?? 'en';
    try {
      final h = await api.health();
      voice.configure(serverVoice: h['sarvam'] == true);
    } catch (_) {}
    await refresh();
    if (_disposed) return;
    unawaited(loadCollections());
    unawaited(loadAgent());
    _listen();
    // Backup in case the live stream drops on a mobile network.
    _poll = Timer.periodic(const Duration(seconds: 15), (_) => refresh());
  }

  Future<void> setLang(String l) async {
    lang = l;
    unawaited(loadCollections());
    notifyListeners();
    await api.writePref('lang', l);
    await refresh();
  }

  void _listen() {
    _events?.cancel();
    _events = api.events().listen((_) => refresh(), onError: (_) => _relisten(), onDone: _relisten);
  }

  void _relisten() {
    if (_disposed || loggedOut) return;
    Future<void>.delayed(const Duration(seconds: 3), () {
      if (!_disposed && !loggedOut) _listen();
    });
  }

  Future<void> refresh() async {
    try {
      final s = await api.state(cid: cid, after: _after, lang: lang);
      if (_disposed) return;
      state = s;
      offline = false;
      cid = (s['balance']?['customer_id'] as int?) ?? cid;
      final audit = (s['audit'] as List?) ?? [];
      if (audit.isNotEmpty) _after = audit.first['id'] as int;
      notifyListeners();
      for (final n in ((s['notices'] as List?) ?? []).cast<String>()) {
        notices.add(n);
        unawaited(voice.say(n, lang));
      }
    } on ApiException catch (e) {
      if (e.unauthorized) return logout();
    } catch (_) {
      if (!offline && !_disposed) {
        offline = true;
        notifyListeners();
      }
    }
  }

  /// Shows one customer's passbook.
  Future<void> select(int id) async {
    cid = id;
    notifyListeners();
    await refresh();
  }

  Future<void> logout() async {
    loggedOut = true;
    _events?.cancel();
    _poll?.cancel();
    await api.logout();
    notifyListeners();
  }

  Future<void> run(String action, {Map<String, dynamic>? data, bool speak = true}) async {
    if (busy) return;
    busy = true;
    notifyListeners();
    await voice.silence();
    try {
      final r = await api.owner(action, cid: cid == 0 ? null : cid, lang: lang, data: data);
      show(r, speak: speak);
    } on ApiException catch (e) {
      if (e.unauthorized) return logout();
      answer = e.message;
    } on TimeoutException {
      answer = t('timeoutErr');
    } catch (_) {
      answer = t('offline');
    } finally {
      busy = false;
      notifyListeners();
      await refresh();
      // Finished (saved or cancelled, nothing left to review): clear the old conversation.
      if ((action == 'save' || action == 'cancel') && pending == null) {
        action == 'cancel' ? clearTalk() : _clearSoon();
      }
    }
  }

  int _talkId = 0;

  /// Empties the conversation area on the Speak tab.
  void clearTalk() {
    _talkId++;
    heard = '';
    answer = '';
    reply = {};
    notifyListeners();
  }

  /// Leaves the "done" message up long enough to read, unless a new turn starts.
  void _clearSoon() {
    final id = ++_talkId;
    Future.delayed(const Duration(seconds: 4), () {
      if (!_disposed && id == _talkId && !busy && pending == null) clearTalk();
    });
  }

  void show(Map<String, dynamic> r, {bool speak = true}) {
    _talkId++;
    reply = r;
    if (r['customer_id'] is int) cid = r['customer_id'] as int;
    answer = (r['say'] ?? '').toString();
    notifyListeners();
    if (speak) unawaited(voice.say(answer, lang));
    if (guideActive) unawaited(_listenAfterQuestion());
  }

  /// True while the agent is walking the owner through adding a customer.
  bool get guideActive {
    final g = reply['guide'];
    return g is Map && const {'name', 'phone', 'phone_check', 'consent'}.contains(g['step']);
  }

  /// "New customer": the agent asks for name, number and consent one at a time.
  Future<void> startGuide() async {
    heard = '';
    answer = t('thinking');
    notifyListeners();
    await run('guide_customer');
  }

  /// After the agent asks its question out loud, open the mic so the owner can just answer.
  Future<void> _listenAfterQuestion() async {
    final id = _talkId;
    await Future.delayed(const Duration(milliseconds: 500));
    final until = DateTime.now().add(const Duration(seconds: 25));
    while (voice.speaking && DateTime.now().isBefore(until)) {
      await Future.delayed(const Duration(milliseconds: 150));
    }
    if (_disposed || id != _talkId || busy || voice.listening || !guideActive) return;
    _downAt = DateTime.now();
    tapMode = true;
    voice.onSilence = () {
      if (tapMode) _finish();
    };
    final err = await voice.start(lang);
    if (err != null) {
      tapMode = false;
      notices.add(err);
    }
    notifyListeners();
  }

  void ask(String q) {
    q = q.trim();
    if (q.isEmpty) return;
    _talkId++;
    heard = q;
    answer = t('thinking');
    notifyListeners();
    run('ask', data: {'q': q});
  }

  /// True after a quick tap: keep listening until a second tap or silence.
  bool tapMode = false;
  DateTime? _downAt;

  /// Mic pressed. Pressing again while in tap mode finishes the turn.
  Future<void> micDown() async {
    if (voice.listening && tapMode) return _finish();
    if (voice.listening || busy) return;
    _downAt = DateTime.now();
    tapMode = false;
    voice.onSilence = () {
      if (tapMode) _finish();
    };
    final err = await voice.start(lang);
    if (err != null) notices.add(err);
    notifyListeners();
  }

  /// Mic released: a short tap switches to tap mode, a hold finishes the turn.
  Future<void> micUp() async {
    if (!voice.listening || tapMode) return;
    final held = DateTime.now().difference(_downAt ?? DateTime.now());
    if (held < const Duration(milliseconds: 450)) {
      tapMode = true;
      notifyListeners();
      return;
    }
    await _finish();
  }

  bool _finishing = false;
  Future<void> _finish() async {
    if (_finishing || !voice.listening) return;
    _finishing = true;
    tapMode = false;
    try {
      await _turn();
    } finally {
      _finishing = false;
    }
  }

  Future<void> _turn() async {
    unawaited(HapticFeedback.lightImpact());
    answer = t('thinking');
    notifyListeners();
    final turn = await voice.stop(lang);
    if (turn.error != null) {
      answer = turn.error == 'tooShort' ? t('didntHear') : turn.error!;
      notifyListeners();
      return;
    }
    heard = turn.transcript;
    if (turn.result != null) {
      // The server already ran the request and is playing its spoken reply.
      show(turn.result!, speak: false);
      await refresh();
    } else if (turn.transcript.isNotEmpty) {
      ask(turn.transcript);
    } else {
      answer = t('didntHear');
      notifyListeners();
    }
  }

  // Plain-language actions used by buttons.
  void giveCredit(String name, String amount) => ask('$name took $amount on credit');
  void gotPayment(String name, String amount) => ask('$name paid $amount');
  void addCustomer(String name, String phone) => ask('Add new customer $name, ${phone.isNotEmpty ? 'phone $phone' : 'no phone'}');
  Future<void> save(Map<String, dynamic> d, {String phone = '', bool agree = false}) =>
      run('save', data: {'pending_id': d['pending_id'], 'phone': phone, 'agree': agree});
  Future<void> cancel() async {
    if (voice.listening) await voice.silence();
    tapMode = false;
    await run('cancel', speak: false);
  }

  @override
  void dispose() {
    _disposed = true;
    _events?.cancel();
    _poll?.cancel();
    notices.close();
    voice.dispose();
    super.dispose();
  }
}
