import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart' show Size, SizedBox;
import 'package:khata_merchant/api.dart';
import 'package:khata_merchant/main.dart';

final _state = {
  'shop': 'Sri Lakshmi Stores',
  'customers': [
    {'id': 1, 'name': 'Ramesh Kumar', 'consent': 1, 'lang': 'en', 'phone': '9000000001', 'due': '₹1,050', 'due_paise': 105000, 'waiting': 1, 'disputed': 0},
    {'id': 2, 'name': 'Priya Sharma', 'consent': 1, 'lang': 'hi', 'phone': '9000000003', 'due': '₹0', 'due_paise': 0, 'waiting': 0, 'disputed': 0},
  ],
  'total_due': '₹1,050',
  'rows': [
    {'id': 110, 'type': 'credit', 'amount': '₹250', 'status': 'DISPUTED', 'date': '2026-12-15', 'version': 1, 'detail': ''},
    {'id': 100, 'type': 'payment', 'amount': '₹150', 'status': 'VERIFIED_BY_PAYMENT', 'date': '2026-12-05', 'version': 1, 'detail': ''},
  ],
  'messages': [],
  'audit': [
    {'id': 7, 'ts': 1797310284.0, 'actor': 'owner', 'event': 'BLOCKED', 'name': null, 'entry_id': null, 'detail': 'delete'},
  ],
  'notices': [],
  'awaiting_count': 0,
  'selected_risk': {'label': 'Watch', 'reasons': ['Oldest unpaid credit is 20 days old']},
  'balance': {'customer_id': 1, 'name': 'Ramesh Kumar', 'total': '₹1,050', 'confirmed': '₹500', 'unconfirmed': '₹550', 'disputed': '₹0'},
  'pending': null,
};

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  test('login stores token and sends it as Bearer on later calls', () async {
    final seen = <String, String?>{};
    final api = KhataApi(client: MockClient((req) async {
      seen[req.url.path] = req.headers['Authorization'];
      if (req.url.path == '/api/v1/auth/login') return _json({'ok': true, 'token': 'abc.def', 'expires_in': 60});
      return _json(_state);
    }));
    await api.restore();
    await api.login('pass');
    await api.state();
    expect(seen['/api/v1/auth/login'], isNull);
    expect(seen.entries.firstWhere((e) => e.key.startsWith('/api/v1/state/')).value, 'Bearer abc.def');
    expect(api.sessionId, startsWith('app-'));
  });

  test('401 surfaces as unauthorized, failover flag is read', () async {
    final api = KhataApi(client: MockClient((req) async {
      if (req.url.path.contains('/voice/')) return _json({'failover': true, 'error': 'Sarvam STT unavailable'}, 503);
      return _json({'error': 'Unauthorized'}, 401);
    }));
    await api.restore();
    await expectLater(api.state(), throwsA(isA<ApiException>().having((e) => e.unauthorized, 'unauthorized', true)));
    await expectLater(api.voice([0, 1], 'en'), throwsA(isA<ApiException>().having((e) => e.failover, 'failover', true)));
  });

  testWidgets('speak, customers and customer page show plain words', (tester) async {
    final api = KhataApi(client: MockClient((req) async {
      final p = req.url.path;
      if (p.endsWith('/auth/status')) return _json({'required': false, 'authenticated': true});
      if (p.endsWith('/health')) return _json({'ok': true, 'sarvam': false});
      if (p.contains('/events/')) return http.Response('', 404);
      return _json(_state);
    }));
    tester.view.physicalSize = const Size(1080, 3600);
    tester.view.devicePixelRatio = 2.5;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(KhataApp(api: api));
    for (var i = 0; i < 15; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    // Speak tab
    expect(find.text('Customers owe you'), findsOneWidget);
    expect(find.text('₹1,050'), findsOneWidget);
    expect(find.text('Tap or hold to talk'), findsOneWidget);
    expect(find.text('Give credit'), findsOneWidget);
    expect(find.text('Got payment'), findsOneWidget);
    // Customers tab: highest balance first, settled customer says All paid
    await tester.tap(find.text('Customers').last);
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Ramesh Kumar'), findsOneWidget);
    expect(find.text('1 waiting'), findsOneWidget);
    expect(find.text('All paid'), findsOneWidget);
    // Customer page
    await tester.tap(find.text('Ramesh Kumar'));
    for (var i = 0; i < 10; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    expect(find.text('Recent entries'), findsOneWidget);
    expect(find.text('−₹150'), findsOneWidget);
    expect(find.text('Customer says the amount is wrong'), findsOneWidget);
    expect(find.textContaining('You decide.'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
    await tester.pump(const Duration(seconds: 4));
  });

  testWidgets('credit check says who can get khata, QR requests can be added', (tester) async {
    final posted = <String>[];
    final api = KhataApi(client: MockClient((req) async {
      final p = req.url.path;
      if (p.endsWith('/auth/status')) return _json({'required': false, 'authenticated': true});
      if (p.endsWith('/health')) return _json({'ok': true, 'sarvam': false});
      if (p.contains('/events/')) return http.Response('', 404);
      if (p.contains('/join-link/')) return _json({'url': 'https://example.test/join/abc'});
      if (p.contains('/risk/')) {
        return _json({'advisory': true, 'customers': [
          {'customer_id': 1, 'name': 'Ramesh Kumar', 'score': 82, 'label': 'Pause new credit', 'room': '₹0',
           'facts': {'outstanding': '₹900', 'oldest_unpaid_days': 77, 'last_payment_days': 42, 'late_count': 2, 'repaid_pct': 10, 'has_history': true}},
          {'customer_id': 2, 'name': 'Priya Sharma', 'score': 5, 'label': 'OK', 'room': '₹400',
           'facts': {'outstanding': '₹150', 'oldest_unpaid_days': 3, 'last_payment_days': 2, 'late_count': 0, 'repaid_pct': 95, 'has_history': true}},
        ]});
      }
      if (p.contains('/owner/')) {
        posted.add(req.body);
        return _json({'say': 'Added Mohan Das.', 'created': true});
      }
      return _json({..._state, 'join_requests': [
        {'id': 'r1', 'name': 'Mohan Das', 'phone': '9876501234', 'lang': 'te'},
      ]});
    }));
    tester.view.physicalSize = const Size(1080, 3600);
    tester.view.devicePixelRatio = 2.5;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(KhataApp(api: api));
    for (var i = 0; i < 15; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    await tester.tap(find.text('Credit check'));
    for (var i = 0; i < 5; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    expect(find.text('Can I give khata?'), findsOneWidget);
    expect(find.text('Stop credit'), findsOneWidget);
    expect(find.text('Give khata'), findsOneWidget);
    expect(find.text('Paid late 2 times (after 30 days)'), findsOneWidget);
    expect(find.text('Pays back on time'), findsOneWidget);
    // QR sign-up request shows on Customers with one-tap add
    await tester.tap(find.text('Customers').last);
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Show QR'), findsOneWidget);
    expect(find.text('Mohan Das'), findsOneWidget);
    expect(find.text('98••••••34'), findsOneWidget);
    await tester.tap(find.text('Add to khata'));
    for (var i = 0; i < 5; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    for (var i = 0; i < 30; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    expect(posted.single, contains('"action":"approve_join"'));
    expect(posted.single, contains('"rid":"r1"'));
    await tester.pumpWidget(const SizedBox());
    await tester.pump(const Duration(seconds: 4));
  });

  testWidgets('khata agent: briefing, reasons, how it decided, owner approves', (tester) async {
    final posted = <String>[];
    var inbox = {
      'run': {
        'id': 'r1', 'mode': 'ai:gemini', 'lang': 'en', 'at': DateTime.now().millisecondsSinceEpoch / 1000,
        'briefing': 'Suresh is 77 days late. I suggest a firm reminder and pausing his credit.',
        'trace': [
          {'step': 1, 'tool': 'list_customers', 'args': {}, 'result': '{}'},
          {'step': 2, 'tool': 'customer_profile', 'args': {'customer_id': 1}, 'result': '{}'},
          {'step': 3, 'tool': 'propose_reminder', 'args': {'customer_id': 1}, 'result': '{"refused": "amount"}'},
          {'step': 4, 'tool': 'finish', 'args': {}, 'result': 'done'},
        ],
      },
      'actions': [
        {'id': 'a1', 'kind': 'reminder', 'customer_id': 1, 'name': 'Ramesh Kumar', 'due': '₹900', 'message': 'Namaste Ramesh, ₹900 is due.',
         'reason': 'Oldest bill 35 days, paid 75% of recent credit', 'wa_url': 'https://wa.me/919000000001?text=x'},
        {'id': 'a2', 'kind': 'credit_limit', 'customer_id': 1, 'name': 'Ramesh Kumar', 'limit': '₹0', 'reason': '2 late payments'},
      ],
    };
    final api = KhataApi(client: MockClient((req) async {
      final p = req.url.path;
      if (p.endsWith('/auth/status')) return _json({'required': false, 'authenticated': true});
      if (p.endsWith('/health')) return _json({'ok': true, 'sarvam': false});
      if (p.contains('/events/')) return http.Response('', 404);
      if (p.contains('/agent/inbox/')) return _json(inbox);
      if (p.contains('/collections/')) return _json({'plan': [], 'skipped': [], 'report': {}, 'total': '₹0', 'say': ''});
      if (p.contains('/owner/') && req.body.contains('agent_action')) {
        posted.add(req.body);
        inbox = {...inbox, 'actions': (inbox['actions'] as List).where((a) => !req.body.contains('"${(a as Map)['id']}"')).toList()};
        return _json({'ok': true});
      }
      return _json(_state);
    }));
    tester.view.physicalSize = const Size(1080, 4200);
    tester.view.devicePixelRatio = 2.5;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(KhataApp(api: api));
    for (var i = 0; i < 15; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    expect(find.text('Khata Agent'), findsOneWidget);
    expect(find.text('2 to approve'), findsOneWidget);
    expect(find.textContaining('Suresh is 77 days late'), findsOneWidget);
    await tester.tap(find.text('Khata Agent'));
    for (var i = 0; i < 10; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    expect(find.text('The agent checked 3 things before deciding'), findsOneWidget);
    expect(find.text('Oldest bill 35 days, paid 75% of recent credit'), findsOneWidget);
    expect(find.text('Pause new credit'), findsOneWidget);
    expect(find.text('Send on WhatsApp'), findsOneWidget);
    await tester.tap(find.text('How the agent decided'));
    await tester.pump(const Duration(milliseconds: 200));
    expect(find.text('Studied the history of · Ramesh Kumar'), findsOneWidget);
    expect(find.textContaining('refused by safety rules, fixed it'), findsOneWidget);
    await tester.tap(find.text('Skip').last);
    for (var i = 0; i < 10; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    expect(posted.single, contains('"id":"a2"'));
    expect(posted.single, contains('"approve":false'));
    expect(find.text('Pause new credit'), findsNothing);
    await tester.pumpWidget(const SizedBox());
    await tester.pump(const Duration(seconds: 4));
  });

  testWidgets('passcode screen appears when the server requires login', (tester) async {
    final api = KhataApi(client: MockClient((req) async => _json({'required': true, 'authenticated': false})));
    await tester.pumpWidget(KhataApp(api: api));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Enter shop passcode'), findsOneWidget);
    expect(find.text('Unlock'), findsOneWidget);
    await tester.pump(const Duration(seconds: 1));
  });
}
