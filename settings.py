"""Delivery settings (out/settings.json) and the nightly launchd job that follows them.

The job is only loaded when you switch daily delivery on in the page's Settings; it is unloaded when you switch it off.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
STORE = HERE / "out" / "settings.json"
LABEL = "com.tomorrowsyou.brief"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
DEFAULTS = {"delivery_time": "21:00", "delivery_enabled": False, "channels": {"phone": True},
            "timezone": "Europe/London"}
TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


def load():
    try:
        return {**DEFAULTS, **json.loads(STORE.read_text())}
    except Exception:
        return dict(DEFAULTS)


def validate(changes):
    """Returns (settings, error)."""
    current = load()
    time = str(changes.get("delivery_time", current["delivery_time"])).strip()
    if not TIME.fullmatch(time):
        return current, "Use a 24-hour time like 21:00."
    enabled = changes.get("delivery_enabled", current["delivery_enabled"])
    if not isinstance(enabled, bool):
        return current, "delivery_enabled must be true or false."
    return {**current, "delivery_time": time, "delivery_enabled": enabled}, None


def render_plist(time):
    hour, minute = (int(x) for x in time.split(":"))
    python = HERE / ".venv" / "bin" / "python"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>{python if python.exists() else sys.executable}</string>
    <string>{HERE / "notify.py"}</string>
  </array>
  <key>WorkingDirectory</key><string>{HERE}</string>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>{hour}</integer><key>Minute</key><integer>{minute}</integer></dict>
  <key>StandardOutPath</key><string>{HERE / "out" / "notify.log"}</string>
  <key>StandardErrorPath</key><string>{HERE / "out" / "notify.log"}</string>
</dict>
</plist>
"""


def _launchctl(*args):
    return subprocess.run(["launchctl", *args], capture_output=True, text=True, timeout=10)


def apply(settings, plist_path=PLIST, load_job=True):
    """Unload the old job, then write and load a new one only if delivery is on."""
    domain = f"gui/{os.getuid()}"
    if load_job:
        _launchctl("bootout", f"{domain}/{LABEL}")  # fine if it wasn't loaded
    if not settings["delivery_enabled"]:
        if plist_path.exists():
            plist_path.unlink()
        return
    plist_path.parent.mkdir(parents=True, exist_ok=True)
    plist_path.write_text(render_plist(settings["delivery_time"]))
    if load_job:
        run = _launchctl("bootstrap", domain, str(plist_path))
        if run.returncode != 0:
            raise RuntimeError(f"launchctl couldn't load the job: {run.stderr.strip()[:200]}")


def save(changes):
    settings, error = validate(changes)
    if error:
        return None, error
    before = load()
    if (before["delivery_enabled"], before["delivery_time"]) != (settings["delivery_enabled"], settings["delivery_time"]) \
            or (settings["delivery_enabled"] and not PLIST.exists()):
        apply(settings)
    STORE.parent.mkdir(exist_ok=True)
    STORE.write_text(json.dumps(settings, indent=2))
    return settings, None


def _set(key):
    return bool(os.environ.get(key, "").strip())


def _row(name, key, secret, detail=""):
    import envfile

    hint = envfile.hint(key)
    return {"name": name, "key": key, "secret": secret, "status": "Connected" if _set(key) else "Not set",
            "detail": " · ".join(x for x in (detail, f"ends {hint}" if hint else "") if x)}


def connections():
    """Status rows for the Settings panel, from which .env keys are set. Never returns secret values."""
    try:
        last = json.loads((HERE / "out" / "schedule_status.json").read_text())
    except Exception:
        last = {}
    seen = lambda name: {"ok": "Connected", "skipped": "Skipped last time"}.get(last.get(name), "Not checked yet")
    ics = _set("CALENDAR_ICS_URL")
    return {
        "sources": [
            _row("Google Calendar", "CALENDAR_ICS_URL", True, "iCal link saved" if ics else "Paste your secret iCal link"),
            {"name": "Apple Calendar", "status": "Not used (Google link set)" if ics else seen("calendar")},
            {"name": "Apple Reminders", "status": seen("reminders")},
            {"name": "What's on tomorrow box", "status": "Connected", "detail": "Always on"},
        ],
        "services": [
            _row("Parallel (research)", "PARALLEL_API_KEY", True),
            _row("ElevenLabs key", "ELEVENLABS_API_KEY", True),
            _row("ElevenLabs voice ID", "ELEVENLABS_VOICE_ID", False, "Your cloned voice" if _set("ELEVENLABS_VOICE_ID") else "Stock voice"),
            _row("ElevenLabs live agent ID", "ELEVENLABS_AGENT_ID", False),
            _row("VEED avatar key", "VEED_API_KEY", True),
            _row("Phone notification (ntfy topic)", "NTFY_TOPIC", False, "Subscribe in the ntfy app"),
        ],
        "whatsapp": [
            _row("Twilio Account SID", "TWILIO_ACCOUNT_SID", True),
            _row("Twilio auth token", "TWILIO_AUTH_TOKEN", True),
            _row("Your WhatsApp number", "WHATSAPP_TO", True),
            _row("Sandbox sender", "WHATSAPP_FROM", True),
        ],
        "coming_soon": ["WhatsApp", "Gmail", "Outlook calendar", "Todoist"],
    }
