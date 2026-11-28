"""Step 1 smoke test: one cheap call per service.   python check_setup.py"""
import os
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).parent
load_dotenv(HERE / ".env")
(HERE / "out").mkdir(exist_ok=True)


def check(name, fn):
    try:
        print(f"[ok]   {name}: {fn()}")
    except Exception as e:
        print(f"[FAIL] {name}: {e}")


import parallel_api as P  # noqa: E402

check("Parallel Search", lambda: P.search("London weather tomorrow", ["London weather tomorrow"], 1)[0]["title"])
check("Parallel Decisions", lambda: P.decide(
    {"city": "London"}, {"rain": "Will it rain in London tomorrow?"})[0])
check("Parallel Responses", lambda: P.respond("In one short sentence: what day of the week is it today in London?")[:120])

if os.environ.get("ELEVENLABS_API_KEY"):
    from voice import speak
    check("ElevenLabs TTS", lambda: speak("Hello. It's me. From tomorrow.", HERE / "out" / "hello.mp3"))
else:
    print("[skip] ElevenLabs: ELEVENLABS_API_KEY not set")

if os.environ.get("VEED_API_KEY"):
    import veed
    check("VEED key", lambda: type(veed.Veed(api_key=os.environ["VEED_API_KEY"])).__name__ + " client created")
else:
    print("[skip] VEED: VEED_API_KEY not set (only needed for the demo video)")
