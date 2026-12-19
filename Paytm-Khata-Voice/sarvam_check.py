import os
from pathlib import Path
from sarvamai import SarvamAI

env_path = Path(__file__).with_name('.env')
if env_path.exists():
    for line in env_path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            k, v = line.split('=', 1)
            os.environ.setdefault(k.strip(), v.strip())

key = os.getenv('SARVAM_API_KEY', '').strip()
if not key:
    raise SystemExit('SARVAM_API_KEY is missing. Paste your key into .env and re-run.')

client = SarvamAI(api_subscription_key=key)
res = client.chat.completions(
    model='sarvam-105b-conversations',
    messages=[{'role': 'user', 'content': 'Say hello in one short sentence for a kirana khata assistant.'}],
)
print(res.choices[0].message.content)
