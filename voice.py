"""ElevenLabs: speak as you (cloned voice) and transcribe your follow-up questions."""
import io
import os

from elevenlabs.client import ElevenLabs

_client = None


def client():
    global _client
    if _client is None:
        _client = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])
    return _client


def speak(text, out_path):
    voice_id = os.environ.get("ELEVENLABS_VOICE_ID") or "JBFqnCBsd6RMkjVDRZzb"  # fallback stock voice
    audio = client().text_to_speech.convert(
        voice_id,
        text=text,
        model_id="eleven_multilingual_v2",
        output_format="mp3_44100_128",
    )
    with open(out_path, "wb") as f:
        for chunk in audio:
            f.write(chunk)
    return out_path


def transcribe(audio_bytes, filename="question.webm"):
    buf = io.BytesIO(audio_bytes)
    buf.name = filename
    res = client().speech_to_text.convert(file=buf, model_id="scribe_v2")
    return (getattr(res, "text", "") or "").strip()
