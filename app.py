"""Tomorrow's You: web app.   python app.py   then open http://localhost:5050"""
import json
import os
import threading
import time
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, send_from_directory

HERE = Path(__file__).parent
load_dotenv(HERE / ".env")

import brain  # noqa: E402
import headlines  # noqa: E402
import notify  # noqa: E402
import plans  # noqa: E402
import settings  # noqa: E402
import whatsapp  # noqa: E402
import voice  # noqa: E402

OUT = HERE / "out"
OUT.mkdir(exist_ok=True)
app = Flask(__name__)
STATE = {}


def _load_cached():
    p = OUT / "brief.json"
    if p.exists():
        STATE.update(json.loads(p.read_text()))


@app.get("/")
def index():
    page = app.make_response(render_template("index.html", agent_id=os.environ.get("ELEVENLABS_AGENT_ID", ""),
                                             templates={k: bool(v["sid"]) for k, v in whatsapp.TEMPLATES.items()},
                                             photo=_face_photo().name if _face_photo() else "",
                                             backdrop="face_anchor_wide.jpg" if (OUT / "face_anchor_wide.jpg").exists() else ""))
    page.headers["Cache-Control"] = "no-store"
    return page


@app.get("/out/<path:name>")
def out_file(name):
    return send_from_directory(OUT, name)


@app.get("/api/brief")
def get_brief():
    if not STATE:
        _load_cached()
    if not STATE:
        return jsonify({"empty": True})
    return jsonify({**STATE, "has_video": (OUT / "brief.mp4").exists()})


@app.post("/api/brief")
def make_brief():
    try:
        fresh = notify.generate()
    except Exception as e:  # never fail the demo: fall back to the last saved brief
        app.logger.exception("brief failed")
        if not STATE:
            _load_cached()
        return jsonify({**STATE, "error": f"Couldn't reach tomorrow just now ({type(e).__name__}). "
                                          "Showing the last brief.", "has_video": (OUT / "brief.mp4").exists()})
    STATE.clear()
    STATE.update(fresh)
    return jsonify({**STATE, "has_video": (OUT / "brief.mp4").exists()})


@app.get("/api/headlines")
def get_headlines():
    try:
        return jsonify(headlines.get(brain.load_profile()))
    except Exception:
        return jsonify({"updated": None, "items": []})


VIDEO = {"state": "idle", "started": None, "error": None}


def _face_photo():
    """The best photo for the avatar: the news-anchor portrait, then the cleaned portrait, then the original."""
    return next((p for p in (OUT / "face_anchor.jpg", OUT / "face_news.jpg", OUT / "face_new.jpg") if p.exists()), None)


RENDERS = {  # what each render uses and makes; both cost VEED credit, so only a click starts one
    "avatar": {"audio": OUT / "brief.mp3", "out": OUT / "brief.mp4", "missing": "Make a brief first: out/brief.mp3 is missing."},
    "presenter": {"audio": OUT / "narration.mp3", "out": OUT / "presenter.mp4", "missing": "out/narration.mp3 is missing."},
}


def _seconds(path):
    import subprocess
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                    capture_output=True, text=True, timeout=10).stdout)
    except Exception:
        return None


def _render_video(kind):
    import make_video
    try:
        make_video.make_video(_face_photo(), RENDERS[kind]["audio"], log=app.logger.info, out=RENDERS[kind]["out"])
        VIDEO.update(state="done")
    except Exception as e:
        VIDEO.update(state="error", error=str(e)[:300])


@app.post("/api/video")
def start_video():
    """Renders with VEED (costs money). Only ever started by this request, never automatically."""
    kind = (request.get_json(silent=True) or {}).get("kind", "avatar")
    if kind not in RENDERS:
        return jsonify({"error": "Unknown render."}), 400
    if VIDEO["state"] == "rendering":
        return jsonify({"error": "Already rendering."}), 409
    if not _face_photo():
        return jsonify({"error": "Missing photo: add out/face_anchor.jpg first."}), 400
    if not RENDERS[kind]["audio"].exists():
        return jsonify({"error": RENDERS[kind]["missing"]}), 400
    VIDEO.update(state="rendering", started=time.time(), error=None, kind=kind)
    threading.Thread(target=_render_video, args=(kind,), daemon=True).start()
    return jsonify(video_status().get_json()), 202


@app.get("/api/video/cost")
def video_cost():
    """Seconds and estimated VEED cost (about $0.08 a second at 480p) for each render."""
    out = {}
    for kind, r in RENDERS.items():
        seconds = _seconds(r["audio"]) if r["audio"].exists() else None
        out[kind] = {"seconds": round(seconds, 1) if seconds else None,
                     "dollars": round(seconds * 0.08, 2) if seconds else None, "exists": r["out"].exists()}
    return jsonify(out)


@app.get("/api/video/status")
def video_status():
    elapsed = round(time.time() - VIDEO["started"]) if VIDEO["started"] else 0
    return jsonify({"state": VIDEO["state"], "kind": VIDEO.get("kind"), "elapsed": elapsed, "error": VIDEO["error"],
                    "has_video": (OUT / "brief.mp4").exists()})


@app.get("/api/settings")
def get_settings():
    return jsonify({**settings.load(), "connections": settings.connections()})


@app.post("/api/settings/connection")
def save_connection():
    import envfile

    body = request.get_json(silent=True) or {}
    error = envfile.save(str(body.get("name") or ""), body.get("value"))
    if error:
        return jsonify({"error": error}), 400
    return jsonify({"connections": settings.connections()})


@app.post("/api/settings")
def save_settings():
    try:
        saved, error = settings.save(request.get_json(silent=True) or {})
    except Exception as e:
        return jsonify({"error": f"Couldn't update the nightly job: {str(e)[:200]}"}), 500
    if error:
        return jsonify({"error": error}), 400
    return jsonify({**saved, "connections": settings.connections()})


@app.get("/api/plans")
def list_plans():
    return jsonify({"date": plans.tomorrow(), "plans": plans.for_tomorrow()})


@app.post("/api/plans")
def add_plan():
    if "audio" in request.files:
        try:
            text = voice.transcribe(request.files["audio"].read(), "plan.webm")
        except Exception:
            return jsonify({"error": "I couldn't hear that. Try typing it."}), 400
    else:
        text = (request.form.get("text") or (request.get_json(silent=True) or {}).get("text") or "").strip()
    if not text:
        return jsonify({"error": "Say or type what's on tomorrow."}), 400
    added = plans.add(text)
    return jsonify({"heard": text, "added": added, "plans": plans.for_tomorrow()})


@app.delete("/api/plans")
def remove_plan():
    plans.remove((request.get_json(silent=True) or {}).get("id"))
    return jsonify({"plans": plans.for_tomorrow()})


@app.get("/api/links")
def list_links():
    return jsonify(brain.load_profile().get("links", []))


@app.post("/api/links")
def add_link():
    url = (request.form.get("url") or "").strip()
    if not url.startswith(("http://", "https://")):
        return jsonify({"error": "Paste a full link that starts with https://"}), 400
    profile = brain.load_profile()
    links = [l for l in profile.get("links", []) if l["url"] != url]
    links.append({"url": url, "note": (request.form.get("note") or "").strip() or None})
    profile["links"] = links
    brain.save_profile(profile)
    return jsonify(links)


@app.delete("/api/links")
def remove_link():
    url = (request.get_json(silent=True) or {}).get("url")
    profile = brain.load_profile()
    profile["links"] = [l for l in profile.get("links", []) if l["url"] != url]
    brain.save_profile(profile)
    return jsonify(profile["links"])


@app.post("/api/notify")
def send_to_phone():
    if not STATE:
        _load_cached()
    if not STATE:
        return jsonify({"error": "Make a brief first."}), 400
    return jsonify({**notify.send(STATE), "topic": notify.topic()})


@app.post("/api/whatsapp")
def send_to_whatsapp():
    if not STATE:
        _load_cached()
    if not STATE:
        return jsonify({"error": "Make a brief first."}), 400
    if not whatsapp.configured():
        return jsonify({"error": "WhatsApp isn't set up yet (Twilio keys or number missing in .env)."}), 400
    try:
        template = (request.get_json(silent=True) or {}).get("template") or "appointment"
        if template not in whatsapp.TEMPLATES:
            return jsonify({"error": f"Unknown template {template}"}), 400
        return jsonify(whatsapp.send(STATE, "Tomorrow's You\n\n" + notify.message_text(STATE, 300), template))
    except Exception as e:
        message = str(e) if isinstance(e, RuntimeError) else f"WhatsApp send failed: {e}"
        return jsonify({"error": message[:200]}), 502


@app.post("/api/ask")
def ask():
    if not STATE:
        _load_cached()
    if "audio" in request.files:
        question = voice.transcribe(request.files["audio"].read(), "question.webm")
    else:
        question = (request.form.get("text") or "").strip()
    if not question:
        return jsonify({"error": "I didn't catch that."}), 400
    answer = brain.answer_question(brain.load_profile(), STATE.get("facts", {}),
                                   STATE.get("brief", ""), question)
    name = f"answer_{int(time.time())}.mp3"
    voice.speak(answer, OUT / name)
    return jsonify({"question": question, "answer": answer, "audio": f"/out/{name}"})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=False, threaded=True)
