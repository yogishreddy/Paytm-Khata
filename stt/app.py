"""Paytm Khata STT microservice — self-hosted faster-whisper (CTranslate2).

Receives a short recorded audio clip, returns the transcript. Runs fully
locally on CPU (int8). The model is loaded once at startup and cached in a
mounted volume so restarts are fast.
"""
import os
import tempfile

from fastapi import FastAPI, File, Form, UploadFile
from faster_whisper import WhisperModel

MODEL_NAME = os.environ.get("WHISPER_MODEL", "small")
COMPUTE = os.environ.get("WHISPER_COMPUTE", "int8")

# Load once at import so readiness reflects a usable model.
model = WhisperModel(MODEL_NAME, device="cpu", compute_type=COMPUTE)

app = FastAPI(title="Paytm Khata STT")


@app.get("/stt/health")
def health():
    return {"status": "ok", "model": MODEL_NAME, "compute": COMPUTE}


@app.post("/stt/transcribe")
async def transcribe(audio: UploadFile = File(...), language: str = Form("en")):
    data = await audio.read()
    suffix = os.path.splitext(audio.filename or "")[1] or ".webm"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(data)
        path = f.name
    try:
        # language='en' forces Latin/romanized output (matches the roman NLU);
        # pass '' to let Whisper auto-detect native script instead.
        lang = language or None
        segments, info = model.transcribe(
            path,
            language=lang,
            task="transcribe",
            beam_size=1,
            no_speech_threshold=0.5,
            condition_on_previous_text=False,
        )
        text = "".join(seg.text for seg in segments).strip()
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    return {"text": text, "language": getattr(info, "language", language)}
