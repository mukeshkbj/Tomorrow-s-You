"""Capture the stills make_demo.py needs from the running app (http://127.0.0.1:5050) into out/demo_assets/.

    pip install playwright pillow && python -m playwright install chromium   (once, outside the app venv is fine)
    python tools/capture_demo.py

It only looks and opens Settings; it never clicks anything that sends, renders or spends.
Reminder text that mentions "PegaWorld" is blurred wherever it appears.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "out" / "demo_assets"
URL = "http://127.0.0.1:5050/"
VP = {"width": 1280, "height": 720}
BLUR = """() => { const hide = () => document.querySelectorAll('main *, .ticker *').forEach(el => {
  const own = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(' ');
  if (/pega.?world/i.test(own)) el.style.filter = 'blur(7px)'; });
  hide(); new MutationObserver(hide).observe(document.body, { subtree: true, childList: true, characterData: true }); }"""

CARD = """<html><head><link href="https://fonts.googleapis.com/css2?family=Oswald:wght@500;700&display=swap" rel="stylesheet">
<style>body{margin:0;width:1280px;height:720px;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:18px;
background:radial-gradient(900px 420px at 20% -80px,rgba(229,37,42,.35),transparent 70%),#07070b;color:#fff;font-family:Oswald,'Arial Narrow',sans-serif;text-align:center}
.k{background:#e5252a;padding:8px 14px;border-radius:4px;letter-spacing:.14em;text-transform:uppercase;font-size:20px;font-weight:700}
h1{margin:0;font-size:84px;letter-spacing:.02em;text-transform:uppercase;line-height:1}h1 span{color:#e5252a}
h2{margin:0;font-size:40px;font-weight:500;max-width:1000px;line-height:1.2}p{margin:0;font:500 26px/1.3 -apple-system,Helvetica,sans-serif;color:#c9c8d6}
.q{font-size:52px;font-weight:700;text-transform:uppercase;line-height:1.25;margin:0}.q span{color:#e5252a}
.bar{position:absolute;bottom:0;left:0;right:0;height:10px;background:#e5252a}</style></head><body>BODY<div class="bar"></div></body></html>"""
CARDS = {
    "card_problem": '<span class="k">Every night</span><p class="q">Will the trains run?<br>Will it rain?<br>Is the gym <span>even open?</span><br>Buy now, or wait?</p>',
    "card_title": '<span class="k">● Live from tomorrow</span><h1>Tomorrow\'s <span>You</span></h1><h2>Prepare yourself for tomorrow.</h2>'
                  '<p>A voice note from your future self · Parallel · ElevenLabs · VEED</p>',
    "card_end": '<h1>Tomorrow\'s <span>You</span></h1><h2>Prepare yourself for tomorrow.</h2><p>Team 79 · Build Circuit 2026</p>',
}


def main():
    A.mkdir(parents=True, exist_ok=True)
    exe = sys.argv[1] if len(sys.argv) > 1 else None  # optional path to a Chromium binary
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe, headless=True, args=["--autoplay-policy=no-user-gesture-required"])
        page = b.new_page(viewport=VP)
        for name, body in CARDS.items():
            page.set_content(CARD.replace("BODY", body)); page.wait_for_load_state("networkidle"); page.wait_for_timeout(300)
            page.screenshot(path=str(A / f"{name}.png"))
        page.close()

        page = b.new_page(viewport=VP)
        page.add_init_script("try { localStorage.removeItem('onairMode') } catch (e) {}")
        page.goto(URL, wait_until="load"); page.wait_for_timeout(2500)
        page.evaluate(BLUR); page.evaluate("() => document.getElementById('faceVideo')?.pause()")
        page.wait_for_timeout(300)
        page.screenshot(path=str(A / "channel.png"))
        call = page.locator("#call").bounding_box()
        page.click("#openSettings"); page.wait_for_timeout(800)
        page.screenshot(path=str(A / "settings_delivery.png"))
        delivery = page.locator("#deliveryTime").bounding_box()
        (A / "focus.json").write_text(json.dumps({"call": call, "delivery": delivery}))
        b.close()
    print("captured into", A)


if __name__ == "__main__":
    main()
