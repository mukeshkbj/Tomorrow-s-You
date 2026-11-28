"""Clone YOUR voice with ElevenLabs Instant Voice Cloning.

Record 1 to 2 minutes of yourself talking naturally (phone voice memo is fine), then:
    python setup_voice.py my_voice.m4a [more_samples.m4a ...]
It prints the voice id and writes it into .env.
"""
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).parent
load_dotenv(HERE / ".env")

from voice import client  # noqa: E402

if len(sys.argv) < 2:
    sys.exit(__doc__)

files = [open(p, "rb") for p in sys.argv[1:]]
res = client().voices.ivc.create(name="Tomorrow's Me", files=files, remove_background_noise=True, labels={})
voice_id = res.voice_id
print("Voice id:", voice_id)

env = HERE / ".env"
text = env.read_text() if env.exists() else ""
if re.search(r"^ELEVENLABS_VOICE_ID=.*$", text, flags=re.M):
    text = re.sub(r"^ELEVENLABS_VOICE_ID=.*$", f"ELEVENLABS_VOICE_ID={voice_id}", text, flags=re.M)
else:
    text += f"\nELEVENLABS_VOICE_ID={voice_id}\n"
env.write_text(text)
print("Saved to .env")
