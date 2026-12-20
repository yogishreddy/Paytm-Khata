import 'package:material_ui/material_ui.dart';

import 'model.dart';

const navy = Color(0xFF002970);
const cyan = Color(0xFF00BAF2);
const green = Color(0xFF0B8A5F);
const amber = Color(0xFFB26A00);
const red = Color(0xFFC0392B);
const ink = Color(0xFF102949);
const muted = Color(0xFF5B6B7F);
const page = Color(0xFFF4F7FB);

ThemeData khataTheme() {
  final scheme = ColorScheme.fromSeed(seedColor: navy, primary: navy, secondary: cyan, surface: Colors.white);
  return ThemeData(
    colorScheme: scheme,
    scaffoldBackgroundColor: page,
    appBarTheme: const AppBarTheme(
      backgroundColor: page,
      surfaceTintColor: Colors.transparent,
      foregroundColor: ink,
      elevation: 0,
      centerTitle: false,
    ),
    textTheme: const TextTheme(
      headlineMedium: TextStyle(fontSize: 30, fontWeight: FontWeight.w800, color: ink, letterSpacing: -.5),
      titleLarge: TextStyle(fontSize: 20, fontWeight: FontWeight.w700, color: ink),
      titleMedium: TextStyle(fontSize: 17, fontWeight: FontWeight.w600, color: ink),
      bodyLarge: TextStyle(fontSize: 17, color: ink, height: 1.45),
      bodyMedium: TextStyle(fontSize: 15, color: ink),
      bodySmall: TextStyle(fontSize: 13, color: muted),
    ),
    cardTheme: CardThemeData(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20), side: const BorderSide(color: Color(0xFFE3EAF3))),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(64, 54),
        textStyle: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(64, 54),
        textStyle: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      contentPadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 16),
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(16), borderSide: const BorderSide(color: Color(0xFFD7E1EC))),
      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(16), borderSide: const BorderSide(color: Color(0xFFD7E1EC))),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: Colors.white,
      indicatorColor: const Color(0xFFDDF4FF),
      height: 72,
      labelTextStyle: WidgetStateProperty.all(const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
    ),
  );
}

class Brand extends StatelessWidget {
  const Brand({super.key, this.size = 26});
  final double size;
  @override
  Widget build(BuildContext context) => FittedBox(
        fit: BoxFit.scaleDown,
        alignment: Alignment.centerLeft,
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          Text('pay', style: TextStyle(fontSize: size, fontWeight: FontWeight.w900, color: navy, letterSpacing: -1.4)),
          Text('tm', style: TextStyle(fontSize: size, fontWeight: FontWeight.w900, color: cyan, letterSpacing: -1.4)),
          const SizedBox(width: 8),
          Text('Khata', style: TextStyle(fontSize: size * .62, fontWeight: FontWeight.w700, color: navy)),
        ]),
      );
}

const languages = {'te': 'తెలుగు', 'hi': 'हिन्दी', 'en': 'English'};

/// Opens a simple list of the three languages.
Future<void> pickLanguage(BuildContext context, String current, ValueChanged<String> onPick) {
  return showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    builder: (ctx) => SafeArea(
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        for (final e in languages.entries)
          ListTile(
            minTileHeight: 64,
            title: Text(e.value, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w600)),
            trailing: e.key == current ? const Icon(Icons.check_circle, color: green) : null,
            onTap: () {
              Navigator.pop(ctx);
              onPick(e.key);
            },
          ),
        const SizedBox(height: 8),
      ]),
    ),
  );
}

class LangButton extends StatelessWidget {
  const LangButton({super.key, required this.lang, required this.onPick});
  final String lang;
  final ValueChanged<String> onPick;
  @override
  Widget build(BuildContext context) => TextButton.icon(
        onPressed: () => pickLanguage(context, lang, onPick),
        icon: const Icon(Icons.translate, size: 20),
        label: Text(languages[lang] ?? 'English', style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
      );
}

/// Turns a ledger status into plain words and a colour.
(String, Color) statusLabel(KhataModel m, String status) => switch (status) {
      'CONFIRMED' => (m.t('confirmed'), green),
      'VERIFIED_BY_PAYMENT' => (m.t('verifiedByPayment'), green),
      'PENDING_CONFIRMATION' => (m.t('waitingCustomer'), amber),
      'UNCONFIRMED' => (m.t('unconfirmed'), amber),
      'DISPUTED' => (m.t('disputedHelp'), red),
      'VOID' => (m.t('void'), muted),
      'SUPERSEDED' => (m.t('superseded'), muted),
      _ => (status, muted),
    };

class Pill extends StatelessWidget {
  const Pill(this.text, this.color, {super.key});
  final String text;
  final Color color;
  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        decoration: BoxDecoration(color: color.withValues(alpha: .1), borderRadius: BorderRadius.circular(20)),
        child: Text(text, style: TextStyle(color: color, fontSize: 12.5, fontWeight: FontWeight.w600)),
      );
}

class Avatar extends StatelessWidget {
  const Avatar(this.name, {super.key, this.size = 46});
  final String name;
  final double size;
  @override
  Widget build(BuildContext context) {
    final parts = name.trim().split(RegExp(r'\s+'));
    final initials = parts.take(2).map((p) => p.isEmpty ? '' : p.characters.first).join().toUpperCase();
    return CircleAvatar(
      radius: size / 2,
      backgroundColor: const Color(0xFFDDF4FF),
      child: Text(initials, style: TextStyle(color: const Color(0xFF00649C), fontWeight: FontWeight.w700, fontSize: size * .36)),
    );
  }
}

/// Asks for one value in a large, simple dialog.
Future<String?> askValue(BuildContext context, KhataModel m, String title, String hint,
    {TextInputType type = TextInputType.text, String? confirm}) {
  final c = TextEditingController();
  return showDialog<String>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title, style: Theme.of(context).textTheme.titleLarge),
      content: TextField(
        controller: c,
        autofocus: true,
        keyboardType: type,
        style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w600),
        decoration: InputDecoration(hintText: hint),
        onSubmitted: (v) => Navigator.pop(ctx, v.trim()),
      ),
      actionsPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
      actions: [
        Row(children: [
          Expanded(child: OutlinedButton(onPressed: () => Navigator.pop(ctx), child: Text(m.t('cancel')))),
          const SizedBox(width: 12),
          Expanded(child: FilledButton(onPressed: () => Navigator.pop(ctx, c.text.trim()), child: Text(confirm ?? m.t('next')))),
        ]),
      ],
    ),
  );
}

const amountKeyboard = TextInputType.numberWithOptions(decimal: true);
