import 'dart:async';
import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:uuid/uuid.dart';

/// Server address. Override at build time:
/// flutter run --dart-define=API_BASE=https://your-host
const apiBase = String.fromEnvironment(
  'API_BASE',
  defaultValue: 'https://paytm-khata.onrender.com',
);

class ApiException implements Exception {
  ApiException(this.message, {this.status = 0, this.failover = false});
  final String message;
  final int status;
  final bool failover;
  bool get unauthorized => status == 401;
  @override
  String toString() => message;
}

/// Talks to the Khata Voice backend under /api/v1.
class KhataApi {
  KhataApi({http.Client? client, FlutterSecureStorage? storage})
      : _http = client ?? http.Client(),
        _store = storage ?? const FlutterSecureStorage();

  final http.Client _http;
  final FlutterSecureStorage _store;
  static const _timeout = Duration(seconds: 20);

  String? _token;
  late String sessionId;

  Uri _u(String path, [Map<String, String>? q]) =>
      Uri.parse('$apiBase/api/v1$path').replace(queryParameters: q);

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (_token != null) 'Authorization': 'Bearer $_token',
      };

  /// Loads the saved token and session id. Returns true if a token exists.
  Future<bool> restore() async {
    _token = await _store.read(key: 'token');
    sessionId = await _store.read(key: 'sid') ?? '';
    if (sessionId.isEmpty) {
      sessionId = 'app-${const Uuid().v4()}';
      await _store.write(key: 'sid', value: sessionId);
    }
    return _token != null;
  }

  /// True when the server does not ask for a passcode, or our token works.
  Future<bool> isAuthenticated() async {
    final r = await _get('/auth/status');
    return r['required'] != true || r['authenticated'] == true;
  }

  Future<void> login(String passcode) async {
    final r = await _send('POST', '/auth/login', {'passcode': passcode});
    final tok = r['token'] as String?;
    if (tok != null) {
      _token = tok;
      await _store.write(key: 'token', value: tok);
    }
  }

  Future<String?> readPref(String key) => _store.read(key: 'pref_$key');
  Future<void> writePref(String key, String value) => _store.write(key: 'pref_$key', value: value);

  Future<void> logout() async {
    _token = null;
    await _store.delete(key: 'token');
  }

  Future<Map<String, dynamic>> health() => _get('/health');

  Future<Map<String, dynamic>> state({int cid = 0, int after = -1, String lang = 'en'}) =>
      _get('/state/$sessionId', {'cid': '$cid', 'after': '$after', 'lang': lang});

  /// Runs an owner action: ask, save, cancel, balance, risk, qr, resend, void, correct.
  Future<Map<String, dynamic>> owner(String action, {int? cid, String lang = 'en', Map<String, dynamic>? data}) =>
      _send('POST', '/owner/$sessionId', {'action': action, 'cid': cid, 'lang': lang, ...?data});

  /// Every customer's repayment pattern, highest concern first (advisory only).
  Future<Map<String, dynamic>> risk() => _get('/risk/$sessionId');

  /// Khata Agent: latest briefing, its reasoning steps and pending suggestions.
  Future<Map<String, dynamic>> agentInbox() => _get('/agent/inbox/$sessionId');

  /// Runs a full agent review (several AI steps; can take up to a minute).
  Future<Map<String, dynamic>> agentReview(String lang) =>
      _send('POST', '/agent/review/$sessionId?lang=$lang', {}, timeout: const Duration(seconds: 75));

  /// Ask the agent anything about the shop.
  Future<Map<String, dynamic>> agentAsk(String q, String lang) =>
      _send('POST', '/agent/ask/$sessionId', {'q': q, 'lang': lang}, timeout: const Duration(seconds: 60));

  /// Collections agent: today's reminder plan, skipped customers and results.
  Future<Map<String, dynamic>> collections(String lang) => _get('/collections/$sessionId', {'lang': lang});

  /// The link customers open by scanning the shop's QR code.
  Future<Map<String, dynamic>> joinLink() => _get('/join-link/$sessionId');

  /// Sends recorded speech to the server (Sarvam speech-to-text and voice reply).
  Future<Map<String, dynamic>> voice(List<int> wav, String lang) async {
    final req = http.MultipartRequest('POST', _u('/voice/sarvam/$sessionId'))
      ..headers.addAll({if (_token != null) 'Authorization': 'Bearer $_token'})
      ..fields['lang'] = const {'te': 'te-IN', 'hi': 'hi-IN', 'en': 'en-IN'}[lang] ?? lang
      ..files.add(http.MultipartFile.fromBytes('audio', wav, filename: 'speech.wav'));
    final res = await http.Response.fromStream(await _http.send(req).timeout(_timeout));
    return _decode(res);
  }

  /// Live update stream: emits whenever a customer confirms, disputes or stops.
  Stream<void> events() async* {
    final req = http.Request('GET', _u('/events/$sessionId'))..headers.addAll(_headers);
    final res = await _http.send(req);
    if (res.statusCode != 200) throw ApiException('events ${res.statusCode}', status: res.statusCode);
    await for (final line in res.stream.transform(utf8.decoder).transform(const LineSplitter())) {
      if (line.startsWith('data: update')) yield null;
    }
  }

  Future<Map<String, dynamic>> _get(String path, [Map<String, String>? q]) async {
    final res = await _http.get(_u(path, q), headers: _headers).timeout(_timeout);
    return _decode(res);
  }

  Future<Map<String, dynamic>> _send(String method, String path, Map<String, dynamic> body, {Duration? timeout}) async {
    final req = http.Request(method, _u(path))
      ..headers.addAll(_headers)
      ..body = jsonEncode(body);
    final res = await http.Response.fromStream(await _http.send(req).timeout(timeout ?? _timeout));
    return _decode(res);
  }

  Map<String, dynamic> _decode(http.Response res) {
    Map<String, dynamic> body = {};
    try {
      final d = jsonDecode(utf8.decode(res.bodyBytes));
      if (d is Map<String, dynamic>) body = d;
    } catch (_) {}
    if (res.statusCode >= 400 || body['error'] != null) {
      throw ApiException(
        (body['error'] ?? 'Request failed (${res.statusCode})').toString(),
        status: res.statusCode,
        failover: body['failover'] == true,
      );
    }
    return body;
  }
}
