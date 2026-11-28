"""Send tomorrow's brief to WhatsApp through the Twilio WhatsApp Sandbox.

    python whatsapp.py    send the current brief to WHATSAPP_TO

Needs in .env: TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN (or TWILIO_API_KEY + TWILIO_API_SECRET), WHATSAPP_TO.
Join the sandbox first: send the join code from the Twilio console to +1 415 523 8886 on WhatsApp.
The mp3 is uploaded to tmpfiles.org (public for about an hour) because Twilio needs a public media URL.
"""
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).parent
load_dotenv(HERE / ".env")

DEFAULT_FROM = "whatsapp:+14155238886"  # Twilio sandbox; set WHATSAPP_FROM to use another sender
# Trial accounts can only send the sandbox's pre-approved templates, so the brief is squeezed into their variables.
# Only the appointment template's SID is published (Twilio WhatsApp quickstart). For the others, copy the
# ContentSid from the Console's Try WhatsApp > API tab into .env.
TEMPLATES = {
    "appointment": {"sid": "HXb5b62575e6e4ff6129ad7c8efe1f983e",
                    "body": "Your appointment is coming up on {{1}} at {{2}}"},
    "order": {"sid": os.environ.get("WHATSAPP_TEMPLATE_ORDER_SID"),
              "body": "Your {{1}} order of {{2}} has shipped and should be delivered on {{3}}. Details: {{4}}"},
    "verify": {"sid": os.environ.get("WHATSAPP_TEMPLATE_VERIFY_SID"),
               "body": "Your {{1}} code is {{2}}"},
}
TEMPLATE_ERRORS = {21654, 63016}  # ContentSid Required / outside the 24-hour window


def configured():
    has_auth = os.environ.get("TWILIO_AUTH_TOKEN") or (os.environ.get("TWILIO_API_KEY") and os.environ.get("TWILIO_API_SECRET"))
    return bool(os.environ.get("TWILIO_ACCOUNT_SID") and has_auth and os.environ.get("WHATSAPP_TO"))


def _client():
    from twilio.rest import Client

    sid = os.environ["TWILIO_ACCOUNT_SID"]
    if os.environ.get("TWILIO_API_KEY"):
        return Client(os.environ["TWILIO_API_KEY"], os.environ["TWILIO_API_SECRET"], sid)
    return Client(sid, os.environ["TWILIO_AUTH_TOKEN"])


def _whatsapp(number):
    """'+44 7xxx', 'whatsapp:+44...' or 'whatsapp: +44 ...' -> 'whatsapp:+44...'."""
    return "whatsapp:" + re.sub(r"^whatsapp:|\s", "", number.strip(), flags=re.I)


def send(state, text, template="appointment"):
    """Text first, then the voice note as a second message (or as a link if Twilio refuses the media)."""
    from twilio.base.exceptions import TwilioRestException

    from make_video import public_url

    sender = _whatsapp(os.environ.get("WHATSAPP_FROM") or DEFAULT_FROM)
    to = _whatsapp(os.environ["WHATSAPP_TO"])
    messages = _client().messages
    try:
        first = messages.create(from_=sender, to=to, body=text[:1500])
    except TwilioRestException as e:
        if e.code not in TEMPLATE_ERRORS and "ContentSid" not in str(e.msg):
            raise
        return _send_template(messages, sender, to, state, public_url, template)
    result = {"status": first.status, "sid_prefix": first.sid[:6], "sent_as": "text only"}
    if not state.get("audio"):
        return result
    media = public_url(HERE / "out" / "brief.mp3")
    try:
        messages.create(from_=sender, to=to, body="Tomorrow's You: voice note", media_url=[media])
        result["sent_as"] = "text + audio"
    except TwilioRestException as e:
        if e.status != 400:
            raise
        messages.create(from_=sender, to=to, body=f"Voice note (link works for about an hour): {media}")
        result["sent_as"] = "text + audio link"
    return result


def template_variables(state, template="appointment", audio_url=None):
    """Short, single-line values for one sandbox template, filled from the brief."""
    import notify

    facts = state.get("facts", {})
    day = " ".join(facts.get("date", "tomorrow").split()[:3])  # "Sunday 29 November"
    odds = notify._odds_line(facts.get("odds", {}), facts.get("odds_labels"))
    plan = " ".join(f"{p['time']} {p['what']}" for p in facts.get("plans", [])[:1])
    voice = f"Voice note: {audio_url}" if audio_url else "open Tomorrow's You"
    if template == "order":
        values = ["Tomorrow's You", f"a forecast for {day} ({odds})", "tonight at 9pm",
                  f"{plan}. {voice}" if plan else voice]
    elif template == "verify":
        values = [f"Tomorrow's You ({day})", f"{odds}. {plan}. {voice}" if plan else f"{odds}. {voice}"]
    else:
        values = [f"{day} (Tomorrow's You: {odds})" if odds else day,
                  (plan or "9pm") + (f". Voice note: {audio_url}" if audio_url else "")]
    clean = lambda v: re.sub(r"\s+", " ", v).strip(" .")[:200]
    return {str(i + 1): clean(v) for i, v in enumerate(values)}


def preview(state, template, audio_url=None):
    text = TEMPLATES[template]["body"]
    for k, v in template_variables(state, template, audio_url).items():
        text = text.replace("{{" + k + "}}", v)
    return text


def _send_template(messages, sender, to, state, public_url, template):
    sid = TEMPLATES[template]["sid"]
    if not sid:
        raise RuntimeError(f"No ContentSid for the {template} template: set WHATSAPP_TEMPLATE_{template.upper()}_SID in .env")
    audio = public_url(HERE / "out" / "brief.mp3") if state.get("audio") else None
    from twilio.base.exceptions import TwilioRestException

    try:
        msg = messages.create(from_=sender, to=to, content_sid=sid,
                              content_variables=json.dumps(template_variables(state, template, audio)))
    except TwilioRestException as e:
        if e.code in (21655, 92006) or "ContentSid is Invalid" in str(e.msg):
            raise RuntimeError("WhatsApp needs a Twilio template ID for this number; use the phone notification instead") from e
        raise
    return {"status": msg.status, "sid_prefix": msg.sid[:6], "sent_as": f"sent via {template} template"}


if __name__ == "__main__":
    import notify

    state = json.loads((HERE / "out" / "brief.json").read_text())
    print(send(state, "Tomorrow's You\n\n" + notify.message_text(state, 300)))
