import base64
import io
import os
import re
import wave
from pathlib import Path
from sarvamai import AsyncSarvamAI

def load_dotenv():
    env_path = Path(__file__).with_name('.env')
    if env_path.exists():
        for line in env_path.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
                    v = v[1:-1]
                os.environ.setdefault(k.strip(), v)

load_dotenv()

SARVAM_KEY = os.getenv('SARVAM_API_KEY', '').strip()
VOICE_MODE = os.getenv('VOICE_MODE', 'live').strip().lower()
if VOICE_MODE not in ('sarvam', 'live', 'fallback'):
    VOICE_MODE = 'live'

STT_MODEL = os.getenv('SARVAM_STT_MODEL', 'saaras:v4')
TTS_MODEL = os.getenv('SARVAM_TTS_MODEL', 'bulbul:v4-flash')
TTS_SPEAKERS = {'en-IN': 'ishita_en_customer', 'hi-IN': 'ritu_hi_customer', 'te-IN': 'pooja_te_conversation'}

# Sarvam Pay-As-You-Go rates (INR): Saaras ₹0.49/min; Bulbul v4-flash ₹2.00/1000 chars, v3 ₹3.00/1000 chars.
STT_INR_PER_SEC = 0.49 / 60.0
TTS_INR_PER_CHAR = (3.0 if TTS_MODEL == 'bulbul:v3' else 2.0) / 1000.0

_TTS_CACHE: dict[tuple[str, str], str] = {}
FIXED_PHRASES = {
    'Cancelled.',
    'Review the draft and say yes or tap to confirm.',
    'Review the customer details and say yes or tap to confirm.',
    'I can only manage shop records and send entry confirmations.',
    'I couldn’t find that customer.',
    'Please find the customer by name first.',
    'Confirmation sent. Still unconfirmed.',
    'Saved as unconfirmed. No phone number.',
    'Entry voided.',
}


def wav_duration_seconds(audio_bytes: bytes) -> float:
    try:
        with wave.open(io.BytesIO(audio_bytes), 'rb') as w:
            frames = w.getnframes()
            rate = w.getframerate() or 16000
            return max(0.1, frames / rate)
    except Exception:
        return max(0.5, len(audio_bytes) / 32000.0)


def detect_tts_lang(text: str, hint: str = 'en-IN') -> str:
    if re.search(r'[\u0C00-\u0C7F]', text):
        return 'te-IN'
    if re.search(r'[\u0900-\u097F]', text):
        return 'hi-IN'
    h = (hint or 'en-IN')[:2].lower()
    return {'te': 'te-IN', 'hi': 'hi-IN'}.get(h, 'en-IN')


def cap_sentences(text: str, limit: int = 2) -> str:
    parts = re.split(r'(?<=[.!?।])\s+', text.strip())
    return ' '.join(parts[:limit]) if len(parts) > limit else text.strip()


_CLIENTS: dict = {}


def _client():
    # One client per event loop and key, so connections are reused between requests.
    import asyncio
    key = os.getenv('SARVAM_API_KEY', '').strip() or SARVAM_KEY
    if not key:
        raise RuntimeError('SARVAM_API_KEY is not configured.')
    k = (id(asyncio.get_running_loop()), key)
    if k not in _CLIENTS:
        _CLIENTS[k] = AsyncSarvamAI(api_subscription_key=key, timeout=12.0)
    return _CLIENTS[k]


async def sarvam_stt(audio_bytes: bytes, filename: str = 'audio.wav', language_code: str = 'unknown', client=None):
    c = client or _client()
    dur = wav_duration_seconds(audio_bytes)
    resp = await c.speech_to_text.transcribe(
        file=(filename, audio_bytes, 'audio/wav'),
        model=STT_MODEL,
        mode='codemix',
        language_code=language_code or 'unknown',
    )
    transcript = (getattr(resp, 'transcript', None) or '').strip()
    detected = getattr(resp, 'language_code', None) or language_code or 'en-IN'
    return transcript, detected, dur


async def sarvam_tts(text: str, lang_code: str = 'en-IN', client=None):
    spoken = cap_sentences(text, 2)
    if not spoken:
        return None, 0, True
    key = (lang_code, spoken)
    if key in _TTS_CACHE:
        return _TTS_CACHE[key], 0, True
    c = client or _client()
    speaker = os.getenv('SARVAM_TTS_SPEAKER') or (TTS_SPEAKERS.get(lang_code, 'ishita_en_customer') if TTS_MODEL == 'bulbul:v4-flash' else 'priya')
    resp = await c.text_to_speech.convert(
        text=spoken,
        language_code=lang_code,
        speaker=speaker,
        model=TTS_MODEL,
        output_audio_codec='mp3',
        enable_cached_responses=True,
    )
    audios = getattr(resp, 'audios', None) or []
    audio_b64 = audios[0] if audios else None
    if audio_b64 and (spoken in FIXED_PHRASES or len(spoken) <= 80) and len(_TTS_CACHE) < 256:
        _TTS_CACHE[key] = audio_b64
    return audio_b64, len(spoken), False


def calc_spend_inr(stt_seconds: float, tts_chars: int) -> float:
    return round(stt_seconds * STT_INR_PER_SEC + tts_chars * TTS_INR_PER_CHAR, 4)
