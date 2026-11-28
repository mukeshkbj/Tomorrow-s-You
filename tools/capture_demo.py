"""Capture what make_demo.py and the submission form need, from the running app (http://127.0.0.1:5050).

    pip install playwright pillow && python -m playwright install chromium   (once)
    python tools/capture_demo.py [path to a Chromium binary]

Writes stills and a short page recording to out/demo_assets/, and the four form screenshots to
out/submission/ and docs/. It only looks, types into the plan box without submitting, and opens Settings.
It never clicks anything that sends, renders or spends. Reminder text that mentions "PegaWorld" is blurred.
"""
import json
import shutil
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "out" / "demo_assets"
SUB = ROOT / "out" / "submission"
URL = "http://127.0.0.1:5050/"
VP = {"width": 1280, "height": 720}
TYPED = "Pitch practice 3pm"  # typed into the plan box for the shot, never submitted
BLUR = """() => { const hide = () => document.querySelectorAll('main *, .ticker *').forEach(el => {
  const own = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(' ');
  if (/pega.?world/i.test(own)) el.style.filter = 'blur(7px)'; });
  hide(); new MutationObserver(hide).observe(document.body, { subtree: true, childList: true, characterData: true }); }"""
FRESH = "try { localStorage.removeItem('onairMode') } catch (e) {}"

CARD = """<html><head><link href="https://fonts.googleapis.com/css2?family=Oswald:wght@500;700&display=swap" rel="stylesheet">
<style>body{margin:0;width:1280px;height:720px;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:18px;
background:radial-gradient(900px 420px at 20% -80px,rgba(229,37,42,.35),transparent 70%),#07070b;color:#fff;font-family:Oswald,'Arial Narrow',sans-serif;text-align:center}
.k{background:#e5252a;padding:8px 14px;border-radius:4px;letter-spacing:.14em;text-transform:uppercase;font-size:20px;font-weight:700}
h1{margin:0;font-size:84px;letter-spacing:.02em;text-transform:uppercase;line-height:1}h1 span{color:#e5252a}
h2{margin:0;font-size:40px;font-weight:500;max-width:1000px;line-height:1.2}p{margin:0;font:500 26px/1.3 -apple-system,Helvetica,sans-serif;color:#c9c8d6}
.q{font-size:52px;font-weight:700;text-transform:uppercase;line-height:1.25;margin:0}.q span{color:#e5252a}
.bar{position:absolute;bottom:0;left:0;right:0;height:10px;background:#e5252a}</style></head><body>BODY<div class="bar"></div></body></html>"""
CARDS = {
    "card_problem": '<span class="k">Every night</span><p class="q">Will the trains run?<br>Will it rain?<br>Will I make <span>the deadline?</span></p>',
    "card_title": '<span class="k">● Live from tomorrow</span><h1>Tomorrow\'s <span>You</span></h1><h2>Prepare yourself for tomorrow.</h2>'
                  '<p>A voice note from your future self · Parallel · ElevenLabs · VEED</p>',
    "card_end": '<h1>Tomorrow\'s <span>You</span></h1><h2>Prepare yourself for tomorrow.</h2><p>Team 79 · Build Circuit 2026</p>',
}


def open_page(browser, **kw):
    page = browser.new_page(viewport=VP, **kw)
    page.add_init_script(FRESH)
    page.goto(URL, wait_until="load")
    page.wait_for_timeout(2500)
    page.evaluate(BLUR)
    page.evaluate("() => document.getElementById('faceVideo')?.pause()")
    page.wait_for_timeout(300)
    return page


def scroll_to(page, selector, offset=90):
    page.evaluate(f"() => {{ const e = document.querySelector('{selector}'); window.scrollTo(0, e.getBoundingClientRect().top + scrollY - {offset}); }}")
    page.wait_for_timeout(400)


def pair(left, right, out):
    """Two panels side by side under the app's top bar, for the form screenshots."""
    canvas = Image.new("RGB", (1280, 720), (7, 7, 11))
    canvas.paste(Image.open(A / "header.png"), (0, 0))
    for i, name in enumerate((left, right)):
        im = Image.open(A / f"el_{name}.png").convert("RGB")
        scale = min(600 / im.width, 616 / im.height, 1.25)
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
        canvas.paste(im, (27 + i * 626 + (600 - im.width) // 2, 89))
    canvas.save(SUB / out)


def main():
    A.mkdir(parents=True, exist_ok=True)
    SUB.mkdir(parents=True, exist_ok=True)
    exe = sys.argv[1] if len(sys.argv) > 1 else None
    focus = {}
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe, headless=True, args=["--autoplay-policy=no-user-gesture-required"])

        page = b.new_page(viewport=VP)
        for name, body in CARDS.items():
            page.set_content(CARD.replace("BODY", body)); page.wait_for_load_state("networkidle"); page.wait_for_timeout(300)
            page.screenshot(path=str(A / f"{name}.png"))
        page.close()

        # The page loading, with the ticker moving.
        ctx = b.new_context(viewport=VP, record_video_dir=str(A / "rec"), record_video_size=VP)
        page = ctx.new_page(); page.add_init_script(FRESH)
        page.goto(URL, wait_until="load"); page.evaluate(BLUR)
        page.evaluate("() => setTimeout(() => document.getElementById('faceVideo')?.pause(), 300)")
        page.wait_for_timeout(7000)
        ctx.close()
        rec = sorted((A / "rec").glob("*.webm"))[-1]
        shutil.move(rec, A / "loading.webm"); shutil.rmtree(A / "rec", ignore_errors=True)

        # Avatar layers for the real VEED clip: the page with the videos hidden, then the overlays alone.
        page = open_page(b)
        page.evaluate("() => { const v = document.getElementById('faceVideo'); v.pause(); v.currentTime = 0; }")
        rects = page.evaluate("""() => { const r = e => { const b = document.querySelector(e).getBoundingClientRect();
            return [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)]; };
            return { screen: r('#screen'), fg: r('#faceVideo') }; }""")
        page.add_style_tag(content="#faceVideo, #faceVideoBg { visibility:hidden !important; } #screen { background:#000 !important; }")
        page.wait_for_timeout(200)
        page.screenshot(path=str(A / "avatar_base.png"))
        page.add_style_tag(content="html, body, main, .panel, .col, #screen { background:transparent !important; background-image:none !important; }"
                                   " #screen > :not(.onair):not(.modes):not(.datebadge):not(.unmute) { visibility:hidden !important; }"
                                   " .screen { border-color:transparent !important; }")
        page.wait_for_timeout(200)
        x, y, w, h = rects["screen"]
        page.screenshot(path=str(A / "avatar_overlays.png"), clip={"x": x, "y": y, "width": w, "height": h}, omit_background=True)
        (A / "rects.json").write_text(json.dumps(rects))
        page.close()

        # Stills of each part of the page.
        page = open_page(b)
        page.screenshot(path=str(A / "channel.png"))
        page.screenshot(path=str(SUB / "1_channel.png"))
        focus["call"] = page.locator("#call").bounding_box()
        focus["modes"] = page.locator(".modes").bounding_box()
        for selector, name in (("#breakingCard", "breaking"), ("#oddsCard", "odds"), ("#rundownCard", "rundown"), ("#newsCard", "newsroom")):
            scroll_to(page, selector); page.screenshot(path=str(A / f"{name}.png"))
        scroll_to(page, "#rundownCard")
        page.fill("#planText", TYPED)
        page.wait_for_timeout(200); page.screenshot(path=str(A / "plan_typed.png"))
        focus["plan"] = page.locator("#planText").bounding_box()
        page.fill("#planText", "")
        scroll_to(page, "#linksCard", 200); page.screenshot(path=str(A / "links.png"))
        focus["links"] = page.locator("#linksCard").bounding_box()
        page.evaluate("() => window.scrollTo(0, 0)"); page.wait_for_timeout(300)
        page.click("#openSettings"); page.wait_for_timeout(800)
        page.screenshot(path=str(A / "settings_delivery.png"))
        focus["delivery"] = page.locator("#deliveryTime").bounding_box()
        page.evaluate("() => { const d = document.getElementById('settingsDialog'); d.scrollTop = document.getElementById('connSources').offsetTop - 60; }")
        page.wait_for_timeout(400)
        page.screenshot(path=str(A / "settings_connections.png"))
        page.screenshot(path=str(SUB / "4_settings.png"))
        page.close()

        # Panels on their own, for the form screenshots.
        page = open_page(b)
        page.screenshot(path=str(A / "header.png"), clip={"x": 0, "y": 0, "width": 1280, "height": 74})
        page.add_style_tag(content=".topbar, .ticker { display:none !important; }")
        page.wait_for_timeout(200)
        for sel in ("breakingCard", "oddsCard", "rundownCard", "newsCard"):
            page.locator("#" + sel).screenshot(path=str(A / f"el_{sel}.png"))
        b.close()

    (A / "focus.json").write_text(json.dumps(focus))
    pair("breakingCard", "oddsCard", "2_breaking_odds.png")
    pair("rundownCard", "newsCard", "3_rundown_newsroom.png")
    docs = ROOT / "docs"; docs.mkdir(exist_ok=True)
    for f in ("1_channel.png", "2_breaking_odds.png", "3_rundown_newsroom.png", "4_settings.png"):
        shutil.copy(SUB / f, docs / f)
    print("captured into", A, "and", SUB)


if __name__ == "__main__":
    main()
