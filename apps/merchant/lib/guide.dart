import 'package:material_ui/material_ui.dart';

import 'customers.dart';
import 'model.dart';
import 'ui.dart';

/// Step-by-step new customer, led by the agent: name, then phone, then
/// WhatsApp consent. The owner just talks; buttons are there for yes/no and
/// for anyone who would rather type.
class GuideCard extends StatelessWidget {
  const GuideCard({super.key, required this.m});
  final KhataModel m;

  @override
  Widget build(BuildContext context) {
    final g = (m.reply['guide'] as Map).cast<String, dynamic>();
    final step = g['step'] as String;
    final stepNo = (g['step_no'] as int?) ?? 1;
    final name = (g['name'] ?? '').toString();
    final digits = (g['digits'] ?? '').toString();
    final tt = Theme.of(context).textTheme;
    final listening = m.voice.listening;

    Widget big(String label, IconData icon, Color color, String say) => Expanded(
          child: SizedBox(
            height: 58,
            child: FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: color, textStyle: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
              onPressed: m.busy ? null : () => m.ask(say),
              icon: Icon(icon),
              label: Text(label),
            ),
          ),
        );

    return Card(
      color: const Color(0xFFF3FAFF),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20), side: const BorderSide(color: Color(0xFFBFE6FB))),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(18, 16, 18, 14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            const CircleAvatar(radius: 18, backgroundColor: navy, child: Icon(Icons.person_add_alt_1, color: Colors.white, size: 20)),
            const SizedBox(width: 10),
            Expanded(child: Text(m.t('newCustomer'), style: tt.titleMedium?.copyWith(fontWeight: FontWeight.w800))),
            Text(m.t('stepOf').replaceAll('{n}', '$stepNo'), style: tt.bodySmall?.copyWith(fontWeight: FontWeight.w700)),
          ]),
          const SizedBox(height: 10),
          ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: LinearProgressIndicator(value: stepNo / 3, minHeight: 8, backgroundColor: const Color(0xFFDCEAF5), color: cyan),
          ),
          const SizedBox(height: 14),
          if (name.isNotEmpty) _row(Icons.badge_outlined, name, tt, done: step != 'name'),
          if (step == 'phone' || step == 'phone_check' || step == 'consent') _phone(digits, tt, done: step == 'consent'),
          const SizedBox(height: 6),
          Text(m.answer, style: tt.bodyLarge?.copyWith(fontSize: 19, fontWeight: FontWeight.w600)),
          const SizedBox(height: 12),
          if (step == 'phone_check')
            Row(children: [
              big(m.t('yesRight'), Icons.check_rounded, green, 'yes'),
              const SizedBox(width: 10),
              big(m.t('noAgain'), Icons.replay_rounded, red, 'no'),
            ]),
          if (step == 'consent')
            Row(children: [
              big(m.t('guideYes'), Icons.check_rounded, green, 'yes'),
              const SizedBox(width: 10),
              big(m.t('guideNo'), Icons.close_rounded, muted, 'no'),
            ]),
          if (step == 'name' || step == 'phone')
            Row(children: [
              Icon(listening ? Icons.graphic_eq : Icons.mic_none_rounded, color: listening ? red : navy),
              const SizedBox(width: 8),
              Expanded(
                child: Text(listening ? m.t('listeningTap') : m.t(step == 'name' ? 'guideName' : 'guidePhone'),
                    style: tt.titleMedium?.copyWith(color: listening ? red : navy)),
              ),
              if (step == 'phone')
                OutlinedButton(onPressed: m.busy ? null : () => m.ask('no phone'), child: Text(m.t('noPhone'))),
            ]),
          const SizedBox(height: 6),
          Row(children: [
            TextButton.icon(
              onPressed: m.busy
                  ? null
                  : () async {
                      await m.cancel();
                      if (context.mounted) await addCustomerFlow(context, m);
                    },
              icon: const Icon(Icons.keyboard_outlined, size: 18),
              label: Text(m.t('typeInstead')),
            ),
            const Spacer(),
            TextButton(onPressed: m.busy ? null : m.cancel, child: Text(m.t('cancel'))),
          ]),
        ]),
      ),
    );
  }

  Widget _row(IconData icon, String text, TextTheme tt, {bool done = false}) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Row(children: [
          Icon(done ? Icons.check_circle : icon, color: done ? green : navy, size: 22),
          const SizedBox(width: 8),
          Expanded(child: Text(text, style: tt.titleLarge?.copyWith(fontWeight: FontWeight.w800))),
        ]),
      );

  /// Ten boxes that fill in as the owner says the number, so they can see what was heard.
  Widget _phone(String digits, TextTheme tt, {bool done = false}) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Row(children: [
          Icon(done ? Icons.check_circle : Icons.phone_iphone, color: done ? green : navy, size: 22),
          const SizedBox(width: 8),
          for (var i = 0; i < 10; i++) ...[
            if (i == 5) const SizedBox(width: 8),
            Expanded(
              child: Container(
                height: 34,
                margin: const EdgeInsets.symmetric(horizontal: 1.5),
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: i < digits.length ? Colors.white : const Color(0xFFE6EEF5),
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(color: i < digits.length ? cyan : const Color(0xFFD5E3F0)),
                ),
                child: Text(i < digits.length ? digits[i] : '', style: tt.titleMedium?.copyWith(fontWeight: FontWeight.w800)),
              ),
            ),
          ],
        ]),
      );
}
