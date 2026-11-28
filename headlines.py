"""Newsroom: real headlines from the live web (Parallel Search), cached for 20 minutes.

Separate from the brief on purpose, so a slow or failing search can never hold up /api/brief.
"""
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from urllib.parse import urlparse

import parallel_api as P

HERE = Path(__file__).parent
CACHE = HERE / "out" / "headlines.json"
TTL_SECONDS = 20 * 60
QUERY_SECONDS = 8
DESKS = [
    ("Kent", "Latest local news from Gravesend and Kent today", ["Gravesend news", "Kent news today"]),
    ("London", "Latest London news today", ["London news today"]),
    ("Travel", "Service news and disruption for Southeastern trains, the Elizabeth line and TfL",
     ["Southeastern trains disruption", "Elizabeth line news", "TfL service changes"]),
    ("Weather", "News stories about the UK weather this weekend: warnings, rain, wind, cold",
     ["UK weather warning this weekend", "Met Office forecast weekend news"]),
    ("Deals", "UK Black Friday deals on robot vacuums and robot mops", ["Black Friday robot vacuum deal UK"]),
    ("Tech", "The most important AI and technology news today", ["AI news today", "tech news today"]),
]
# Section and landing pages are not headlines: "Latest local news...", "London (Greater London) weather", "AI News Today, ..."
LANDING = re.compile(r"\b(latest|updated daily|news releases|media centre|top stories|line status|deals \||news today|"
                     r"news, reports|guides|daily)\b|deals$|\bnews\s*[—–]|[—–]\s*[\w ]*news\b|"
                     r"^\w[\w ]*\([\w ]+\) weather$|^[\w ]+ \| |⏰", re.I)
MIRRORS = (".pages.dev", ".github.io")
SUFFIX = re.compile(r"\s+[-|–—:]\s+[^-|–—]{2,40}$")  # " - BBC News", " | The Guardian"
_lock = threading.Lock()


def _clean(title):
    title = re.sub(r"\s+", " ", title or "").strip()
    while SUFFIX.search(title) and len(SUFFIX.sub("", title)) > 25:
        title = SUFFIX.sub("", title)
    return title if len(title) <= 110 else title[:107].rsplit(" ", 1)[0] + "…"


def _desks(profile):
    topics = [("Topics", f"The most important news today about {t}", [t]) for t in profile.get("topics", [])]
    return DESKS + topics


def _fetch(profile):
    pool = ThreadPoolExecutor(max_workers=8)
    jobs = {pool.submit(P.search, objective, queries, 4): desk for desk, objective, queries in _desks(profile)}
    done, _ = wait(jobs, timeout=QUERY_SECONDS)
    pool.shutdown(wait=False, cancel_futures=True)
    items, seen = [], set()
    for future, desk in jobs.items():
        if future not in done or future.exception():
            continue
        for r in future.result():
            title = _clean(r.get("title"))
            key = re.sub(r"\W+", "", title.lower())
            host = urlparse(r.get("url") or "").netloc
            stale = r.get("date") and r["date"] < time.strftime("%Y-%m-%d", time.gmtime(time.time() - 7 * 86400))
            if not title or not r.get("url") or key in seen or LANDING.search(title) or host.endswith(MIRRORS) or stale:
                continue
            seen.add(key)
            items.append({"desk": desk, "title": title, "url": r["url"],
                          "source": urlparse(r["url"]).netloc.removeprefix("www.")})
    # Round-robin across desks, so the first few cards cover every desk.
    by_desk = {}
    for item in items:
        by_desk.setdefault(item["desk"], []).append(item)
    rounds = max((len(v) for v in by_desk.values()), default=0)
    return [v[i] for i in range(rounds) for v in by_desk.values() if i < len(v)]


def get(profile):
    """Cached headlines; refreshes after 20 minutes. Never raises."""
    try:
        cached = json.loads(CACHE.read_text()) if CACHE.exists() else None
    except Exception:
        cached = None
    if cached and time.time() - cached.get("updated", 0) < TTL_SECONDS:
        return cached
    if not _lock.acquire(blocking=False):  # another request is already refreshing
        return cached or {"updated": None, "items": []}
    try:
        items = _fetch(profile)
        if not items:
            return cached or {"updated": None, "items": []}
        fresh = {"updated": time.time(), "items": items}
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(fresh, indent=2, ensure_ascii=False))
        return fresh
    except Exception:
        return cached or {"updated": None, "items": []}
    finally:
        _lock.release()
