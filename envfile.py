"""Write single keys to .env safely (atomic replace) and refresh os.environ, for the Settings panel."""
import os
import re
import tempfile
from pathlib import Path

ENV = Path(__file__).parent / ".env"

_secret = re.compile(r"\S{8,300}")
_id = re.compile(r"[A-Za-z0-9_-]{8,64}")
_phone = re.compile(r"\+\d{8,15}")
RULES = {
    "PARALLEL_API_KEY": (_secret, "That doesn't look like an API key."),
    "ELEVENLABS_API_KEY": (_secret, "That doesn't look like an API key."),
    "ELEVENLABS_VOICE_ID": (_id, "A voice ID is 8-64 letters, numbers, - or _."),
    "ELEVENLABS_AGENT_ID": (_id, "An agent ID is 8-64 letters, numbers, - or _."),
    "VEED_API_KEY": (_secret, "That doesn't look like an API key."),
    "NTFY_TOPIC": (re.compile(r"[A-Za-z0-9_-]{1,64}"), "Use 1-64 letters, numbers, - or _."),
    "CALENDAR_ICS_URL": (re.compile(r"(https|webcal)://\S+\.ics(\?\S*)?|https://calendar\.google\.com/\S+"),
                         "Paste the full iCal link (https:// ... .ics)."),
    "TWILIO_ACCOUNT_SID": (re.compile(r"AC[0-9a-f]{32}"), "An Account SID is AC followed by 32 hex characters."),
    "TWILIO_AUTH_TOKEN": (re.compile(r"[0-9a-f]{32}"), "An auth token is 32 hex characters."),
    "WHATSAPP_TO": (_phone, "Use international format, e.g. +447700900123."),
    "WHATSAPP_FROM": (re.compile(r"(whatsapp:)?\+\d{8,15}"), "Use international format, e.g. +447700900123."),
}
SHOW_LAST_4 = {"NTFY_TOPIC", "ELEVENLABS_VOICE_ID", "ELEVENLABS_AGENT_ID"}


def hint(key):
    value = os.environ.get(key, "").strip()
    return f"…{value[-4:]}" if key in SHOW_LAST_4 and value else ""


def save(key, value, path=ENV):
    """Validates against the allowlist, writes atomically, updates os.environ. Returns an error message or None."""
    if key not in RULES:
        return "That setting can't be changed here."
    value = (value or "").strip()
    rule, message = RULES[key]
    if not rule.fullmatch(value):
        return message
    if key == "CALENDAR_ICS_URL":
        value = value.replace("webcal://", "https://", 1)
    text = path.read_text() if path.exists() else ""
    line = f"{key}={value}"
    pattern = re.compile(rf"^{re.escape(key)}=.*$", flags=re.M)
    text = pattern.sub(lambda _: line, text) if pattern.search(text) else text.rstrip("\n") + f"\n{line}\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".env.")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    if path == ENV:
        os.environ[key] = value
        if key == "ELEVENLABS_API_KEY":
            import voice
            voice._client = None  # rebuild with the new key
    return None
