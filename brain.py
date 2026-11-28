"""The brain: gather tomorrow from the live web, then write it as a message from future you.

Run on its own to test:  python brain.py
"""
import datetime as dt
import json
import re
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

import parallel_api as P
import schedule

HERE = Path(__file__).parent
ODDS_SAMPLES = 5  # Decisions answers vary run to run; the brief uses the median
GATHER_SECONDS = 8  # sources slower than this are skipped, so the whole brief stays near 12 s
LINK_OBJECTIVE = ("What matters for the reader tomorrow: dates, deadlines, prices, deal end times, "
                  "stock or delivery, and any action they should take")


def load_profile():
    """Your profile.json (not committed); falls back to profile.example.json on a fresh checkout."""
    path = HERE / "profile.json"
    return json.loads((path if path.exists() else HERE / "profile.example.json").read_text())


def save_profile(profile):
    (HERE / "profile.json").write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n")


def tomorrow():
    return dt.date.today() + dt.timedelta(days=1)


def _safe(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception as e:  # keep the brief going if one source fails
        return {"error": str(e)}


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40]


def _same_page(a, b):
    strip = lambda u: re.sub(r"^https?://(www\.)?", "", (u or "").split("?")[0].split("#")[0]).rstrip("/")
    return bool(a and b) and strip(a) == strip(b)


def _place_for(item, favourites):
    """An event's location, or a favourite place whose alias appears in its title ("gym at Cascades")."""
    text = f"{item.get('location') or ''} {item['title']}".lower()
    favourite = next((f["name"] for f in favourites if any(a in text for a in f.get("aliases", []))), None)
    return favourite or item.get("location") or None


def _hours_for(place, day):
    hours = (place.get("opening_hours") or {}).get(day.strftime("%A").lower())
    if hours is None:
        return "unknown"
    if not hours:
        return "closed"
    return ", ".join(f"{h['opens']}-{h['closes']}" for h in hours)


def gather(profile):
    day = tomorrow()
    date_str = day.strftime("%A %d %B %Y")
    city = profile["city"]
    lines = profile["commute"]["lines"]
    route = profile["commute"]["description"]
    area = profile.get("home_area") or city
    workday = day.strftime("%a") in profile.get("workdays", ["Mon", "Tue", "Wed", "Thu", "Fri"])
    favourites = profile.get("favourite_places", [])
    jobs = {}
    t0 = time.time()

    pool = ThreadPoolExecutor(max_workers=16)
    agenda = pool.submit(schedule.get_tomorrow)  # calendar + reminders, capped inside at ~5 s

    def check_place(place):
        if not place or "place:" + place in jobs:
            return
        query = place if area.lower() in place.lower() else f"{place}, {area}"
        jobs["place:" + place] = pool.submit(_safe, P.places, query, city, 1)
        jobs["hours:" + place] = pool.submit(_safe, P.search, f"Opening hours of {query} on {day.strftime('%A')}s",
                                             [f"{query} opening hours"], 3)

    import plans as added_plans  # local file, instant: start their place checks now, before the calendar answers
    away = False  # a plan somewhere other than home means the journey matters, even on a day off
    for p in added_plans.for_tomorrow():
        place = _place_for({"title": p["title"], "location": p["location"]}, favourites)
        check_place(place)
        away = away or bool(place and area.lower() not in place.lower())
    travel = workday or away
    jobs["weather"] = pool.submit(_safe, P.search,
        f"Weather forecast for {city} on {date_str}: rain, temperature, wind",
        [f"{city} weather forecast {day.isoformat()}", f"{city} weather tomorrow"], 4)
    if travel:
        jobs["commute"] = pool.submit(_safe, P.search,
            f"{route}: planned closures, strikes or delays on {' or '.join(lines)} on {date_str}",
            [f"{l} disruption {day.strftime('%d %B')}" for l in lines] + [f"{' '.join(lines)} planned engineering works"], 5)
    jobs["news"] = pool.submit(_safe, P.search,
        f"The most important news from the last 24 hours about: {', '.join(profile['topics'])}",
        profile["topics"], 5)
    for w in profile["watching"]:
        jobs["shop:" + w["item"]] = pool.submit(_safe, P.shopping, w.get("query", w["item"]), "gb", 5)
    # Real calendar events win over the plans in profile.json; to-dos are listed separately.
    try:
        found, schedule_skipped = agenda.result(timeout=schedule.SOURCE_SECONDS + 1)
    except Exception:
        found, schedule_skipped = [], ["calendar", "reminders"]
    plans = [{"time": i["time"], "what": i["title"], "place": _place_for(i, favourites), "source": i["source"]}
             for i in found if i["source"] != "Reminders"]
    todos = [{"what": i["title"], "due": i.get("due")} for i in found if i["source"] == "Reminders"]
    for ev in plans:
        check_place(ev["place"])

    # The strange part: odds on tomorrow, from Parallel Decisions.
    questions = {"rain": f"Will it rain in {city}, UK at any point on {date_str} ({day.isoformat()})?"}
    if travel:
        questions["commute_disrupted"] = (f"{route}: will there be closures, strikes or significant delays on "
                                          f"{' or '.join(lines)} on the morning of {date_str}?")
    for w in profile["watching"]:
        questions["cheaper_" + _slug(w["item"])] = (
            f"Will {w['item']} be available new from a major UK retailer for under "
            f"£{w['target_price_gbp']} within the next 7 days?")
    links = profile.get("links") or []
    if links:
        jobs["links"] = pool.submit(_safe, P.extract, [l["url"] for l in links], LINK_OBJECTIVE)
    state = {"person_city": city, "date": date_str, "today": dt.date.today().isoformat()}
    for i in range(ODDS_SAMPLES):
        jobs[f"odds{i}"] = pool.submit(_safe, P.decide, state, questions)

    done, _ = wait(jobs.values(), timeout=max(1, GATHER_SECONDS - (time.time() - t0)))
    pool.shutdown(wait=False, cancel_futures=True)
    r = {k: (f.result() if f in done else {"error": "timed out"}) for k, f in jobs.items()}
    failed = {k for k, v in r.items() if isinstance(v, dict) and "error" in v}
    if all(f"odds{i}" in failed for i in range(ODDS_SAMPLES)):
        failed.add("odds")
    failed -= {f"odds{i}" for i in range(ODDS_SAMPLES)}
    failed |= set(schedule_skipped)

    # Shape it into a compact fact sheet.
    facts = {"date": date_str, "city": city, "is_workday": workday, "plans": [], "watching": []}
    facts["schedule"] = [{k: v for k, v in i.items() if v} for i in found]
    facts["todos"] = todos
    facts["weather_sources"] = r["weather"]
    facts["travelling"] = travel
    if travel:
        facts["commute"] = profile["commute"]
        facts["commute_sources"] = r["commute"]
    facts["news"] = r["news"]

    samples, citations = {}, []
    for i in range(ODDS_SAMPLES):
        if isinstance(r[f"odds{i}"], tuple):
            odds, cites = r[f"odds{i}"]
            citations = citations or cites
            for k, v in odds.items():
                if isinstance(v, (int, float)):
                    samples.setdefault(k, []).append(round(v * 100))
    facts["odds"] = {k: round(statistics.median(v)) for k, v in samples.items()}
    facts["odds_samples"] = samples
    facts["odds_labels"] = {"cheaper_" + _slug(w["item"]): w.get("query", w["item"]) for w in profile["watching"]}

    for w in profile["watching"]:
        res = r["shop:" + w["item"]]
        offers = []
        if isinstance(res, list):
            for p in res:
                if p.get("price") is not None:
                    offers.append({"title": p.get("title"), "price": p.get("price"),
                                   "currency": p.get("currency"), "merchant": p.get("merchant"),
                                   "url": p.get("url")})
            offers.sort(key=lambda o: o["price"])
        facts["watching"].append({**w, "best_offers": offers[:3],
                                  "odds_cheaper_7d": facts["odds"].get("cheaper_" + _slug(w["item"]))})

    for ev in plans:
        entry = {k: v for k, v in ev.items() if k != "days"}
        if ev.get("place"):
            res = r["place:" + ev["place"]]
            if isinstance(res, list) and res:
                description = res[0].get("description") or ""
                entry["opening_hours_tomorrow"] = _hours_for(res[0], day)
                entry["address"] = res[0].get("address")
                entry["description"] = description
                entry["permanently_closed"] = "permanently closed" in description.lower()
            hours = r["hours:" + ev["place"]]
            if isinstance(hours, list):
                entry["opening_hours_web"] = [{"url": h["url"], "excerpt": h["excerpt"][:400]} for h in hours]
        facts["plans"].append(entry)

    facts["links"] = []
    pages = {p["url"]: p for p in r["links"]} if isinstance(r.get("links"), list) else {}
    for l in links:
        page = pages.get(l["url"])
        if page:
            entry = {"url": l["url"], "note": l.get("note"), "title": page["title"],
                     "excerpt": page["excerpt"]}
            page_price = re.search(r"£\s?(\d[\d,]*(?:\.\d\d)?)", page["excerpt"] or "")
            listed = [o for w in facts["watching"] for o in w["best_offers"] if _same_page(o.get("url"), l["url"])]
            if page_price:
                entry["price_on_page_gbp"] = float(page_price.group(1).replace(",", ""))
            if listed:
                entry["price_in_shopping_results_gbp"] = listed[0]["price"]
            facts["links"].append(entry)

    facts["citations"] = [c.get("url") for c in citations][:8]
    facts["skipped"] = sorted(failed)
    return facts


PERSONA = """You are {name}'s FUTURE SELF, speaking from the evening of {date}.
You have already lived through tomorrow. You are recording a voice note back to yourself
the night before, to warn and help. Speak in the first person as {name} ("it's me, you, from tomorrow").
Tone: warm, a little uncanny, dry humour, slightly worried, like you know things.

Rules:
- About 110 to 130 words (roughly 45 seconds spoken). Plain spoken English, no lists, no emojis, no markdown.
- Use ONLY the facts below. Never invent events. If the evidence is thin, say you "can't quite remember".
- Turn the odds into gut-feel phrases with the number, e.g. "eighty percent chance the Northern line is a mess, leave at ten to eight".
- Give concrete actions: what to bring, when to leave, whether to buy now or wait, what not to forget.
- If travelling is false, do not mention the commute. If travelling is true on a day off, talk about the journey to my plans (same trains), with its odds.
- plans are my real plans (calendar or added by me). If plans and todos are both empty, say nothing's booked; never make plans up.
- Say what time my first plan starts. If a plan's place is closed or shuts before the plan's time, call it a clash and say so.
- todos are my open reminders: mention the top one or two in a few words.
- If a planned place is permanently_closed or its opening hours are unknown, warn about it and suggest checking, booking, or picking an alternative.
- The odds are the truth. If they disagree with the search excerpts, follow the odds, and always say the rain odds as a number.
- Never mention personal details, habits, past events or belongings that are not in the facts (no "like last time", no headphones, cards or chargers unless listed).
- Any probability above 50 percent is "likely" or "more likely than not"; below 50 percent is "unlikely". Never contradict that (58 percent rain is NOT "more dry than wet").
- If a place's opening_hours_tomorrow disagrees with its opening_hours_web excerpts, say the hours are unclear and tell me to check them before going.
- If the odds of a price drop are 50 percent or more, say so honestly and frame buy-now versus wait as a trade-off, not a confident call.
- For each item in links (pages I asked you to read), give one sentence of advice: what to do about it tomorrow.
- If a link has both price_on_page_gbp and price_in_shopping_results_gbp and they differ, trust the store's own page price and mention the difference in a few words (e.g. "Shopping said £249 but Argos now shows £279").
- Mention one news item only if it truly matters to the topics.
- End with a short, strange sign-off from the future (e.g. "See you tomorrow. Well. See me.").

FACTS (JSON):
{facts}
"""


def _for_prompt(facts, budget=15000):
    """Facts trimmed to fit the answer engine's 20,000-character input limit (excerpts shortened first)."""
    def trim(value, n):
        if isinstance(value, list):
            return [trim(v, n) for v in value]
        if isinstance(value, dict):
            return {k: (v[:n] if k == "excerpt" and isinstance(v, str) else trim(v, n)) for k, v in value.items()}
        return value
    for n in (600, 350, 200, 120):
        text = json.dumps(trim(facts, n), ensure_ascii=False)
        if len(text) <= budget:
            return text
    return text[:budget]


def write_brief(profile, facts):
    prompt = PERSONA.format(name=profile["name"], date=facts["date"], facts=_for_prompt(facts))
    return P.respond(prompt, effort="low").strip()


def fallback_brief(facts):
    """Used when the script writer is down: a plain brief from the odds alone."""
    odds = ", ".join(f"{v} percent {k.replace('cheaper_', 'chance of a price drop on ').replace('_', ' ')}"
                     for k, v in facts["odds"].items())
    return ("It's me, you, from tomorrow. The line's bad tonight, so I can't quite remember the details. "
            + (f"Here's what I can tell you: {odds}. " if odds else "")
            + "See you tomorrow. Well. See me.")


ASK = """You are {name}'s FUTURE SELF, already living {date}. Earlier you sent this voice note:
\"\"\"{brief}\"\"\"
Facts you know: {facts}

Now {name} asks you: "{question}"
Answer in under 60 words, first person, as future {name}. Spoken English, no markdown.
You may look things up on the live web if the facts don't cover it. Keep the slightly uncanny tone."""


def answer_question(profile, facts, brief, question):
    prompt = ASK.format(name=profile["name"], date=facts["date"], brief=brief,
                        facts=_for_prompt(facts, 12000), question=question)
    return P.respond(prompt, effort="low").strip()


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(HERE / ".env")
    prof = load_profile()
    f = gather(prof)
    (HERE / "out").mkdir(exist_ok=True)
    (HERE / "out" / "facts.json").write_text(json.dumps(f, indent=2, ensure_ascii=False))
    print("Odds:", f["odds"])
    print("\n--- brief ---\n")
    print(write_brief(prof, f))
