"""Plans you add for tomorrow ("gym at Cascades 7pm"), stored by date in out/plans.json.

Past dates are dropped on every read, so nothing goes stale.
"""
import datetime as dt
import json
import re
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
STORE = HERE / "out" / "plans.json"
LONDON = ZoneInfo("Europe/London")

PARSE = """Today is {today}. Tomorrow is {tomorrow}.
Turn this note about tomorrow into a JSON array of plans: [{{"time": "HH:MM" (24-hour) or "all day", "title": short, "location": place or ""}}].
Use only what the note says. Reply with the JSON array only, nothing else.
Note: "{text}"
"""


def tomorrow():
    return (dt.datetime.now(LONDON).date() + dt.timedelta(days=1)).isoformat()


def _load():
    try:
        data = json.loads(STORE.read_text())
    except Exception:
        return {}
    today = dt.datetime.now(LONDON).date().isoformat()
    return {day: items for day, items in data.items() if day >= today}


def _save(data):
    STORE.parent.mkdir(exist_ok=True)
    STORE.write_text(json.dumps(data, indent=2, ensure_ascii=False))


def for_tomorrow():
    return _load().get(tomorrow(), [])


def _parse(text):
    import parallel_api as P

    today = dt.datetime.now(LONDON).date()
    reply = P.respond(PARSE.format(today=today.strftime("%A %d %B %Y"),
                                   tomorrow=(today + dt.timedelta(days=1)).strftime("%A %d %B %Y"), text=text))
    found = json.loads(re.search(r"\[.*\]", reply, flags=re.S).group(0))
    out = []
    for p in found:
        time = str(p.get("time") or "").strip()
        out.append({"time": time if re.fullmatch(r"\d{2}:\d{2}|all day", time) else "",
                    "title": str(p.get("title") or "").strip()[:120],
                    "location": str(p.get("location") or "").strip()[:160]})
    return [p for p in out if p["title"]]


def add(text):
    """Parse a note into plans for tomorrow; keeps the raw text as the title if parsing fails."""
    text = re.sub(r"\s+", " ", text).strip()[:300]
    try:
        parsed = _parse(text) or []
    except Exception:
        parsed = []
    parsed = parsed or [{"time": "", "title": text, "location": ""}]
    data = _load()
    day = tomorrow()
    added = [{"id": uuid.uuid4().hex[:8], **p} for p in parsed]
    data[day] = sorted(data.get(day, []) + added, key=lambda p: p["time"] or "99")
    _save(data)
    return added


def remove(plan_id):
    data = _load()
    data = {day: [p for p in items if p["id"] != plan_id] for day, items in data.items()}
    _save({day: items for day, items in data.items() if items})
