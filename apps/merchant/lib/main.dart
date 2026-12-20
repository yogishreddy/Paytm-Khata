import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'home.dart';
import 'model.dart';
import 'strings_app.dart';
import 'ui.dart';

void main() => runApp(KhataApp(api: KhataApi()));

class KhataApp extends StatelessWidget {
  const KhataApp({super.key, required this.api});
  final KhataApi api;

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Paytm Khata',
        debugShowCheckedModeBanner: false,
        theme: khataTheme(),
        home: Gate(api: api),
      );
}

/// Connects to the shop, then shows login or the app. Retries on its own
/// while the server wakes up.
class Gate extends StatefulWidget {
  const Gate({super.key, required this.api});
  final KhataApi api;
  @override
  State<Gate> createState() => _GateState();
}

class _GateState extends State<Gate> {
  bool? _authed;
  bool _failed = false;
  String _lang = 'en';
  KhataModel? _model;

  @override
  void initState() {
    super.initState();
    _check();
  }

  Future<void> _check() async {
    setState(() => _failed = false);
    await widget.api.restore();
    _lang = await widget.api.readPref('lang') ?? 'en';
    // Free servers can take up to a minute to wake: try a few times.
    for (var i = 0; i < 4; i++) {
      try {
        final ok = await widget.api.isAuthenticated();
        if (mounted) setState(() => _authed = ok);
        return;
      } catch (_) {
        await Future<void>.delayed(Duration(seconds: 3 * (i + 1)));
      }
    }
    if (mounted) setState(() => _failed = true);
  }

  @override
  void dispose() {
    _model?.dispose();
    super.dispose();
  }

  void _signedIn() {
    _model?.dispose();
    final m = KhataModel(widget.api)..lang = _lang;
    m.addListener(() {
      if (m.loggedOut && mounted) {
        setState(() {
          _authed = false;
          _model = null;
        });
      }
    });
    setState(() {
      _model = m;
      _authed = true;
    });
  }

  @override
  Widget build(BuildContext context) {
    String t(String k) => tr(_lang, k);
    if (_failed) {
      return Scaffold(
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(32),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              const Icon(Icons.wifi_off, size: 64, color: muted),
              const SizedBox(height: 16),
              Text(t('offline'), textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 20),
              FilledButton(onPressed: _check, child: Text(t('retry'))),
            ]),
          ),
        ),
      );
    }
    if (_authed == null) {
      return Scaffold(
        body: Center(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            const Brand(size: 40),
            const SizedBox(height: 28),
            const CircularProgressIndicator(),
            const SizedBox(height: 14),
            Text(t('connecting')),
          ]),
        ),
      );
    }
    if (_authed == true) {
      if (_model == null) WidgetsBinding.instance.addPostFrameCallback((_) => _signedIn());
      return _model == null ? const Scaffold() : HomeShell(m: _model!);
    }
    return LoginScreen(
      api: widget.api,
      lang: _lang,
      onLang: (l) {
        setState(() => _lang = l);
        widget.api.writePref('lang', l);
      },
      onDone: _signedIn,
    );
  }
}

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, required this.api, required this.lang, required this.onLang, required this.onDone});
  final KhataApi api;
  final String lang;
  final ValueChanged<String> onLang;
  final VoidCallback onDone;
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _code = TextEditingController();
  String? _error;
  bool _busy = false;
  bool _show = false;

  String t(String k) => tr(widget.lang, k);

  Future<void> _submit() async {
    if (_code.text.trim().isEmpty) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.api.login(_code.text.trim());
      widget.onDone();
    } on ApiException catch (e) {
      setState(() => _error = e.unauthorized ? t('passcodeInvalid') : e.message);
    } catch (_) {
      setState(() => _error = t('offline'));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final tt = Theme.of(context).textTheme;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(28),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Align(alignment: Alignment.centerRight, child: LangButton(lang: widget.lang, onPick: widget.onLang)),
              const SizedBox(height: 24),
              const Center(child: Brand(size: 44)),
              const SizedBox(height: 10),
              Center(child: Text(t('tapOrHoldHint'), style: tt.bodySmall?.copyWith(fontSize: 15))),
              const SizedBox(height: 40),
              Text(t('passcodeTitle'), style: tt.titleLarge),
              const SizedBox(height: 12),
              TextField(
                controller: _code,
                obscureText: !_show,
                autofocus: true,
                style: const TextStyle(fontSize: 22, letterSpacing: 2),
                onSubmitted: (_) => _submit(),
                decoration: InputDecoration(
                  errorText: _error,
                  prefixIcon: const Icon(Icons.lock_outline),
                  suffixIcon: IconButton(
                    icon: Icon(_show ? Icons.visibility_off : Icons.visibility),
                    onPressed: () => setState(() => _show = !_show),
                  ),
                ),
              ),
              const SizedBox(height: 16),
              FilledButton(
                onPressed: _busy ? null : _submit,
                child: _busy
                    ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5, color: Colors.white))
                    : Text(t('passcodeSubmit')),
              ),
            ]),
          ),
        ),
      ),
    );
  }
}
