"""Demo bonus: turn your photo + the latest brief audio into a talking video with VEED Fabric 1.0.

    python make_video.py out/face_new.jpg [out/brief.mp3]

Fabric needs PUBLIC urls for the image and audio. If you pass local files, this script
uploads them to tmpfiles.org (temporary, public, deleted after ~60 min). If you'd rather
not, pass https:// urls you host yourself instead of file paths.
Cost: about $0.08 per second at 480p, so a 45 s brief is about $3.60.
"""
import os
import re
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

HERE = Path(__file__).parent
OUT = HERE / "out" / "brief.mp4"
RENDER_SECONDS = 6 * 60
load_dotenv(HERE / ".env")


def public_url(path_or_url):
    """Upload to tmpfiles.org and return a DIRECT file link (not the HTML page), checked with a HEAD request.

    tmpfiles changed: /dl/<id>/<name> now redirects to an HTML page; the real download link carries a
    short-lived token (/dl/<expiry>.<sig>/<id>/<name>) that only appears on the file's page.
    """
    if str(path_or_url).startswith("http"):
        return str(path_or_url)
    with open(path_or_url, "rb") as f:
        r = requests.post("https://tmpfiles.org/api/v1/upload", files={"file": f}, timeout=120)
    r.raise_for_status()
    page_url = r.json()["data"]["url"].replace("http://", "https://", 1)
    page = requests.get(page_url, timeout=30)
    page.raise_for_status()
    match = re.search(r'href="(https://tmpfiles\.org/dl/[^"]+)"', page.text)
    if not match:
        raise RuntimeError("tmpfiles.org didn't give a direct download link")
    url = match.group(1)
    head = requests.head(url, timeout=30, allow_redirects=True)
    kind = head.headers.get("Content-Type", "")
    if head.status_code != 200 or not kind.startswith(("image/", "audio/")):
        raise RuntimeError(f"tmpfiles.org link isn't a direct file (HTTP {head.status_code}, {kind or 'no type'})")
    return url


def make_video(image_path, audio_path=HERE / "out" / "brief.mp3", log=print):
    """Render image + audio with VEED Fabric (480p) into out/brief.mp4. Raises RuntimeError with a clear message."""
    import veed

    for path in (image_path, audio_path):
        if not str(path).startswith("http") and not Path(path).exists():
            raise RuntimeError(f"Missing file: {Path(path).name}")
    if not os.environ.get("VEED_API_KEY"):
        raise RuntimeError("VEED_API_KEY is not set in .env")
    try:
        image, audio = public_url(image_path), public_url(audio_path)
    except Exception as e:
        raise RuntimeError(f"Couldn't upload the photo or audio to tmpfiles.org: {e}") from e
    log("Uploaded. Rendering with Fabric (can take a few minutes)...")
    try:
        job = veed.Veed(api_key=os.environ["VEED_API_KEY"]).fabric.generate(
            audio_url=audio, image_url=image, resolution="480p", timeout=RENDER_SECONDS)
        video_url = job.result.video.url
    except Exception as e:
        raise RuntimeError(f"VEED render failed or took longer than {RENDER_SECONDS // 60} minutes: {e}") from e
    video = requests.get(video_url, timeout=300)
    video.raise_for_status()
    OUT.write_bytes(video.content)
    log(f"Saved {OUT} (the web page will now show it)")
    return OUT


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    make_video(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else HERE / "out" / "brief.mp3")
