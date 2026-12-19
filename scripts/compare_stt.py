"""Compare Sarvam STT transcripts against the local/current path on a folder of audio files."""
import asyncio
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent import Session, connect, norm
from seed import seed
import sarvam_voice


async def compare_folder(folder: pathlib.Path):
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in ('.wav', '.mp3', '.webm', '.ogg', '.m4a'))
    if not files:
        print(f'No audio files found in {folder}')
        return
    db = connect(':memory:')
    seed(db)
    print(f"{'File':<24} | {'Sarvam STT':<40} | {'Normalized / Current Path'}")
    print('-' * 105)
    for path in files:
        data = path.read_bytes()
        try:
            transcript, lang, sec = await sarvam_voice.sarvam_stt(data, path.name)
        except Exception as exc:
            print(f"{path.name:<24} | {'ERROR: ' + type(exc).__name__:<40} | -")
            continue
        s = Session(db and __import__('ledger').Ledger(db))
        r = await s.ask(norm(transcript), lang=lang, online=False)
        summary = f"[{s.provider}] {r.get('say', '')}"
        print(f"{path.name:<24} | {transcript[:40]:<40} | {summary[:40]}")


if __name__ == '__main__':
    target = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
    asyncio.run(compare_folder(target))
