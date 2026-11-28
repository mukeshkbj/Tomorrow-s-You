"""Send tomorrow's brief to your phone with ntfy (https://ntfy.sh, free, no account).

    python notify.py            make a fresh brief, then send it
    python notify.py --current  send the brief already in out/ (no regeneration)

Install the ntfy app on your phone and subscribe to the topic in .env (NTFY_TOPIC).
"""
import base64
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

HERE = Path(__file__).parent
OUT = HERE / "out"
ENV = HERE / ".env"
load_dotenv(ENV)

MAX_ATTACHMENT = 14 * 1024 * 1024


def topic():
    name = os.environ.get("NTFY_TOPIC")
    if not name:
        name = f"tomorrows-you-{secrets.token_hex(8)}"
        text = ENV.read_text() if ENV.exists() else ""
        ENV.write_text(text.rstrip("\n") + f"\nNTFY_TOPIC={name}\n")
        os.environ["NTFY_TOPIC"] = name
    return name


def generate():
    """Research tomorrow, write the brief, speak it. Same files as the web app."""
    import brain
    import voice

    OUT.mkdir(exist_ok=True)
    t0 = time.time()
    profile = brain.load_profile()
    facts = brain.gather(profile)
    try:
        text = brain.write_brief(profile, facts)
    except Exception:
        facts["skipped"].append("script writer")
        text = brain.fallback_brief(facts)
    audio = f"/out/brief.mp3?t={int(time.time())}"
    try:
        voice.speak(text, OUT / "brief.mp3")
    except Exception:
        facts["skipped"].append("voice")
        audio = None
    import threading

    import agent

    def _sync():
        try:
            agent.sync({"brief": text, "facts": facts})
        except Exception:
            pass  # the call keeps the previous brief; the page still works

    threading.Thread(target=_sync, daemon=True).start()
    state = {"brief": text, "facts": facts, "audio": audio, "seconds": round(time.time() - t0, 1)}
    (OUT / "brief.json").write_text(json.dumps(state, indent=2, ensure_ascii=False))
    return state


def _odds_line(odds, labels=None):
    parts = []
    for k, v in odds.items():
        if v is None:
            continue
        label = {"rain": "Rain", "commute_disrupted": "Commute chaos"}.get(k)
        if not label and (labels or {}).get(k):
            label = labels[k].capitalize() + " drop"
        if not label:
            label = re.sub(r"^cheaper_", "", k).replace("_", " ").split(" e g ")[0].capitalize() + " drop"
        parts.append(f"{label} {v}%")
    return " · ".join(parts)


def _utf8(value):
    """ntfy accepts RFC 2047 encoded headers, which lets the title and message carry any character."""
    return "=?UTF-8?B?" + base64.b64encode(value.encode()).decode() + "?="


def message_text(state, limit=200):
    script = state["brief"]
    preview = script if len(script) <= limit else script[:limit].rsplit(" ", 1)[0] + "…"
    odds = _odds_line(state.get("facts", {}).get("odds", {}), state.get("facts", {}).get("odds_labels"))
    return f"{preview}\n\n{odds}" if odds else preview


def send(state):
    """ntfy push with the brief audio (or video) attached."""
    message = message_text(state)

    video = OUT / "brief.mp4"
    attachment = video if video.exists() and video.stat().st_size < MAX_ATTACHMENT else OUT / "brief.mp3"
    filename = "tomorrow.mp4" if attachment.suffix == ".mp4" else "tomorrow.mp3"
    r = requests.put(f"https://ntfy.sh/{topic()}", data=attachment.read_bytes(), timeout=120, headers={
        "Filename": filename,
        "Title": _utf8("Tomorrow's You"),
        "Message": _utf8(message),
        "Tags": "crystal_ball",
    })
    r.raise_for_status()
    return {"status": r.status_code, "attached": filename}


if __name__ == "__main__":
    import whatsapp

    if "--current" in sys.argv:
        state = json.loads((OUT / "brief.json").read_text())
    else:
        state = generate()
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "ntfy", send(state))
    if whatsapp.configured():
        print(time.strftime("%Y-%m-%d %H:%M:%S"), "whatsapp",
              whatsapp.send(state, "Tomorrow's You\n\n" + message_text(state, 300)))
