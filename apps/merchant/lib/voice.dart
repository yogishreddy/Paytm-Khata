import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';
import 'package:speech_to_text/speech_to_text.dart';

import 'api.dart';

/// Which voice path is in use. Shown in the header.
enum VoiceTier { server, device }

/// What happened after the owner let go of the mic.
class VoiceTurn {
  VoiceTurn({this.transcript = '', this.result, this.error});
  final String transcript;

  /// Server reply, when the server already ran the request (server tier).
  final Map<String, dynamic>? result;
  final String? error;
}

const _locales = {'en': 'en-IN', 'hi': 'hi-IN', 'te': 'te-IN'};

/// Hold-to-talk voice with automatic fallback.
///
/// Server tier: record WAV, send to the backend (Sarvam speech-to-text, the
/// ledger agent, Sarvam voice reply). Device tier: phone speech-to-text, then
/// the caller sends the text, and replies are spoken with phone TTS.
/// Any server error switches to the device tier for the rest of the session.
class VoiceController extends ChangeNotifier {
  VoiceController(this.api);

  final KhataApi api;
  final _rec = AudioRecorder();
  final _player = AudioPlayer();
  final _tts = FlutterTts();
  final _stt = SpeechToText();

  VoiceTier tier = VoiceTier.device;
  bool listening = false;
  bool speaking = false;
  String _heard = '';
  String? _wavPath;
  bool _sttReady = false;

  /// Call with the server's /health result.
  void configure({required bool serverVoice}) {
    tier = serverVoice && !kIsWeb ? VoiceTier.server : VoiceTier.device;
    notifyListeners();
  }

  /// Stops any reply that is playing (barge-in).
  Future<void> silence() async {
    // Never let a stuck audio plugin block the next action.
    try {
      await _player.stop().timeout(const Duration(milliseconds: 500));
    } catch (_) {}
    try {
      await _tts.stop().timeout(const Duration(milliseconds: 500));
    } catch (_) {}
    speaking = false;
    notifyListeners();
  }

  Future<String?> start(String lang) async {
    await silence();
    _heard = '';
    if (tier == VoiceTier.server) {
      if (!await _rec.hasPermission()) return 'Microphone permission is needed.';
      final dir = await getTemporaryDirectory();
      _wavPath = '${dir.path}/khata_${DateTime.now().millisecondsSinceEpoch}.wav';
      await _rec.start(
        const RecordConfig(encoder: AudioEncoder.wav, sampleRate: 16000, numChannels: 1),
        path: _wavPath!,
      );
    } else {
      _sttReady = _sttReady || await _stt.initialize();
      if (!_sttReady) return 'Speech recognition is not available on this phone.';
      await _stt.listen(
        onResult: (r) => _heard = r.recognizedWords,
        listenOptions: SpeechListenOptions(localeId: _locales[lang], partialResults: true, cancelOnError: true),
      );
    }
    listening = true;
    notifyListeners();
    return null;
  }

  Future<VoiceTurn> stop(String lang) async {
    listening = false;
    notifyListeners();
    if (tier == VoiceTier.device) {
      await _stt.stop();
      // Give the recognizer a moment to deliver its final words.
      await Future<void>.delayed(const Duration(milliseconds: 350));
      return VoiceTurn(transcript: _heard.trim());
    }
    final path = await _rec.stop() ?? _wavPath;
    if (path == null) return VoiceTurn(error: 'Nothing recorded.');
    final file = File(path);
    final bytes = await file.readAsBytes();
    unawaited(file.delete().catchError((_) => file));
    if (bytes.length < 8000) return VoiceTurn(error: 'Hold the button while you speak.');
    try {
      final r = await api.voice(bytes, lang);
      final audio = r['audio'] as String?;
      if (audio != null) unawaited(_play(base64Decode(audio)));
      return VoiceTurn(
        transcript: (r['transcript'] ?? '').toString(),
        result: (r['result'] as Map?)?.cast<String, dynamic>(),
      );
    } on ApiException catch (e) {
      if (e.unauthorized) rethrow;
      _fallBack();
      return VoiceTurn(error: 'Voice service busy. Switched to phone speech: hold the mic again.');
    } on Exception {
      _fallBack();
      return VoiceTurn(error: 'Network problem. Switched to phone speech: hold the mic again.');
    }
  }

  void _fallBack() {
    tier = VoiceTier.device;
    notifyListeners();
  }

  Future<void> _play(Uint8List mp3) async {
    speaking = true;
    notifyListeners();
    await _player.play(BytesSource(mp3, mimeType: 'audio/mpeg'));
    await _player.onPlayerComplete.first.timeout(const Duration(seconds: 30), onTimeout: () {});
    speaking = false;
    notifyListeners();
  }

  /// Speaks a reply on the phone (device tier, or typed requests).
  Future<void> say(String text, String lang) async {
    if (text.isEmpty) return;
    await silence();
    speaking = true;
    notifyListeners();
    await _tts.setLanguage(_locales[lang] ?? 'en-IN');
    await _tts.awaitSpeakCompletion(true);
    await _tts.speak(text);
    speaking = false;
    notifyListeners();
  }

  @override
  void dispose() {
    _rec.dispose();
    _player.dispose();
    _tts.stop();
    super.dispose();
  }
}
