"""Tomorrow's real schedule: calendar events and to-dos.

    python schedule.py    prints counts per source (no titles)

Sources, each capped at 5 s and skipped on failure:
  1. CALENDAR_ICS_URL in .env (Google Calendar "Secret address in iCal format"), else Apple Calendar.
  2. Apple Reminders: incomplete reminders due tomorrow or overdue (max 5).
  3. Plans you added on the page (out/plans.json), instant and local.
TODO: Gmail (flights, bookings, deliveries) once there is a Gmail connector.
"""
import datetime as dt
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

LONDON = ZoneInfo("Europe/London")
STATUS = Path(__file__).parent / "out" / "schedule_status.json"
SOURCE_SECONDS = 5

CALENDAR_JXA = """
const app = Application("Calendar");
const start = new Date(%(start)d), end = new Date(%(end)d);
const out = [];
for (const cal of app.calendars()) {
  const evs = cal.events.whose({_and: [{startDate: {_greaterThanEquals: start}}, {startDate: {_lessThan: end}}]})();
  for (const e of evs) out.push({title: e.summary(), start: e.startDate().getTime(), allday: e.alldayEvent(), location: e.location() || ""});
}
JSON.stringify(out);
"""

REMINDERS_JXA = """
const app = Application("Reminders");
const end = new Date(%(end)d);
const rs = app.reminders.whose({_and: [{completed: false}, {dueDate: {_lessThan: end}}]})();
JSON.stringify(rs.slice(0, 5).map(r => ({title: r.name(), due: r.dueDate() ? r.dueDate().getTime() : null})));
"""


def _window():
    day = dt.datetime.now(LONDON).date() + dt.timedelta(days=1)
    start = dt.datetime.combine(day, dt.time(), LONDON)
    return day, start, start + dt.timedelta(days=1)


def _jxa(script):
    run = subprocess.run(["osascript", "-l", "JavaScript", "-e", script],
                         capture_output=True, text=True, timeout=SOURCE_SECONDS)
    if run.returncode != 0:
        raise RuntimeError(run.stderr.strip()[:200])
    return json.loads(run.stdout or "[]")


def _hhmm(when):
    return when.astimezone(LONDON).strftime("%H:%M")


def from_ics():
    import icalendar
    import recurring_ical_events

    url = os.environ.get("CALENDAR_ICS_URL", "").strip()
    if not url:
        return None  # not configured: fall back to Apple Calendar
    day, start, end = _window()
    cal = icalendar.Calendar.from_ical(requests.get(url, timeout=SOURCE_SECONDS).content)
    items = []
    for ev in recurring_ical_events.of(cal).between(start, end):
        begin = ev.get("DTSTART").dt
        all_day = not isinstance(begin, dt.datetime)
        items.append({"time": "all day" if all_day else _hhmm(begin), "title": str(ev.get("SUMMARY", "")).strip(),
                      "location": str(ev.get("LOCATION", "") or "").strip(), "source": "Calendar"})
    return items


def from_apple_calendar():
    _, start, end = _window()
    events = _jxa(CALENDAR_JXA % {"start": start.timestamp() * 1000, "end": end.timestamp() * 1000})
    return [{"time": "all day" if e["allday"] else _hhmm(dt.datetime.fromtimestamp(e["start"] / 1000, LONDON)),
             "title": (e["title"] or "").strip(), "location": e["location"].strip(), "source": "Calendar"}
            for e in events]


def from_reminders():
    _, _, end = _window()
    out = []
    for r in _jxa(REMINDERS_JXA % {"end": end.timestamp() * 1000}):
        due = dt.datetime.fromtimestamp(r["due"] / 1000, LONDON) if r["due"] else None
        out.append({"time": "to-do", "title": (r["title"] or "").strip(), "location": "",
                    "due": due.strftime("%a %H:%M") if due else None, "source": "Reminders"})
    return out


def _calendar():
    items = from_ics()
    return items if items is not None else from_apple_calendar()


def get_tomorrow():
    """Returns (items, skipped). Items are sorted by time, with to-dos last."""
    pool = ThreadPoolExecutor(max_workers=2)
    jobs = {"calendar": pool.submit(_calendar), "reminders": pool.submit(from_reminders)}
    done, _ = wait(jobs.values(), timeout=SOURCE_SECONDS + 1)
    pool.shutdown(wait=False, cancel_futures=True)
    import plans

    items = [{"time": p["time"] or "", "title": p["title"], "location": p["location"], "source": "You added",
              "id": p["id"]} for p in plans.for_tomorrow()]
    skipped = []
    for name, future in jobs.items():
        if future in done and not future.exception():
            items += [i for i in future.result() if i["title"]]
        else:
            skipped.append(name)
    try:  # remembered for the Settings panel's Connections list
        STATUS.write_text(json.dumps({name: ("skipped" if name in skipped else "ok") for name in jobs}))
    except Exception:
        pass
    unique, seen = [], set()
    for i in items:
        key = (i["time"], i["title"].lower())
        if key not in seen:
            seen.add(key)
            unique.append(i)
    order = lambda i: (i["source"] == "Reminders", i["time"] != "all day", i["time"] or "99")
    return sorted(unique, key=order), skipped


if __name__ == "__main__":
    from collections import Counter
    from dotenv import load_dotenv

    load_dotenv()
    items, skipped = get_tomorrow()
    print("counts:", dict(Counter(i["source"] for i in items)), "| skipped:", skipped,
          "| ics configured:", bool(os.environ.get("CALENDAR_ICS_URL")))
