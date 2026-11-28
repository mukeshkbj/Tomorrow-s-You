"""Build the submission demo video: out/submission_demo.mp4 (1280x720, h264 + aac).

    python tools/capture_demo.py      # stills from the running app -> out/demo_assets/ (once)
    python make_demo.py               # about a minute
    python make_demo.py --presenter   # same, with the lip-synced presenter clip in the bubble

The narration (out/narration.mp3) drives the timeline. Each section shows the part of the app the narration is
talking about. After "future me reads the news like an anchor" the narration pauses and the REAL VEED avatar
(out/brief.mp4) plays with its own audio for a few seconds. The presenter bubble (bottom right) is a still of
out/face_anchor.jpg with a red ring that pulses with the narration's loudness; it is not lip-synced.
Needs ffmpeg and Pillow.
"""
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).parent
OUT = HERE / "out"
A = OUT / "demo_assets"
FPS = 30
W, H = 1280, 720
BUBBLE = 220
REAL_CLIP = (0.0, 5.5)  # the avatar's own audio: its greeting only (the rest is an older brief)
TAIL = 2.0              # end card holds after the narration ends

# (narration phrase that starts the section, asset, zoom from, zoom to, focus point or None for centre)
SECTIONS = [
    ("Hi, I'm",            "card_problem.png", 1.00, 1.04, None),
    ("So I built",         "card_title.png",   1.00, 1.04, None),
    ("Tonight I told",     "rundown.png",      1.00, 1.10, (1022, 300)),
    ("I typed it",         "plan_typed.png",   1.20, 1.45, "plan"),
    ("It also reads",      "links.png",        1.05, 1.20, "links"),
    ("Then Parallel researches", "loading.webm", None, None, None),
    ("my trains from",     "breaking.png",     1.05, 1.15, (1022, 330)),
    ("and Parallel Decisions", "odds.png",     1.00, 1.10, (1022, 330)),
    ("Then it speaks",     "channel.png",      1.00, 1.12, (417, 330)),
    ("REAL_CLIP",          None,               None, None, None),
    ("I can call",         "channel.png",      1.25, 1.6,  "call"),
    ("In Settings",        "settings_connections.png", 1.00, 1.10, None),
    ("switch between",     "channel.png",      1.6, 2.0,  "modes"),
    ("and pick the",       "settings_delivery.png", 1.0, 1.25, "delivery"),
    ("Prepare yourself",   "card_end.png",     1.00, 1.04, None),
]
CLIP_AFTER = "anchor."  # the real clip goes in right after this word
PHONE_AT = "and pick the"  # the phone screenshot (demo_assets/phone_push.jpg) shows from here
PHONE_SECONDS = 3.0


def run(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out)


def timeline():
    """Start time of each section on the narration, from word timestamps (out/narration_words.json)."""
    words = json.loads((OUT / "narration_words.json").read_text())
    texts = [w["text"].lower().strip(",.:?!") for w in words]

    def find(phrase):
        parts = [p.lower().strip(",.:?!") for p in phrase.split()]
        for i in range(len(texts) - len(parts) + 1):
            if texts[i:i + len(parts)] == parts:
                return words[i]["start"]
        raise SystemExit(f"Phrase not found in the narration: {phrase!r}")

    clip_at = next(w["end"] for w in words if w["text"].lower().endswith(CLIP_AFTER))
    starts = [0.0 if s[0] == "Hi, I'm" else clip_at if s[0] == "REAL_CLIP" else find(s[0]) for s in SECTIONS]
    return starts, clip_at


def still_segment(src, seconds, z0, z1, focus, dest):
    focus_px = None
    if isinstance(focus, str):
        box = json.loads((A / "focus.json").read_text())[focus]
        focus_px = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    elif focus:
        focus_px = focus
    cx, cy = focus_px or (W / 2, H / 2)
    frames = max(1, round(seconds * FPS))
    z = f"{z0}+({z1}-{z0})*on/{frames}"
    x = f"max(0,min(iw-iw/zoom,{cx * 2}-iw/zoom/2))"
    y = f"max(0,min(ih-ih/zoom,{cy * 2}-ih/zoom/2))"
    run("-loop", "1", "-i", A / src, "-frames:v", frames, "-vf",
        f"scale={W * 2}:{H * 2},zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", dest)


def real_clip_segment(dest):
    """The anchor desk with the real VEED video composited into the On-air screen (sharp, feathered, over a blur)."""
    r = json.loads((A / "rects.json").read_text())
    sx, sy, sw, sh = r["screen"]
    fx, fy, fw, fh = r["fg"]
    start, end = REAL_CLIP
    run("-loop", "1", "-i", A / "avatar_base.png", "-ss", start, "-t", end - start, "-i", OUT / "brief.mp4",
        "-loop", "1", "-i", A / "avatar_overlays.png", "-filter_complex",
        f"[1:v]split=2[b][f];"
        f"[b]scale={sw}:-2,crop={sw}:{sh},boxblur=30:3,eq=brightness=-0.28:saturation=1.15,setsar=1[bg];"
        f"[f]scale={fw}:{fh},setsar=1,format=yuva420p[fs];"
        f"color=black:s={fw}x{fh},format=gray,geq=lum='255*clip(min(X/(W*0.14),(W-1-X)/(W*0.14)),0,1)'[mask];"
        f"[fs][mask]alphamerge[fg];"
        f"[0:v][bg]overlay={sx}:{sy}:shortest=1[t1];[t1][fg]overlay={fx}:{fy}[t2];[t2][2:v]overlay={sx}:{sy},fps={FPS},format=yuv420p[v]",
        "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-t", end - start, dest)


def phone_frame(dest, height=460):
    """The phone screenshot in a simple rounded phone body with a shadow, as a transparent PNG."""
    shot = Image.open(A / "phone_push.jpg").convert("RGB")
    bezel, radius = 12, 38
    screen_h = height - bezel * 2
    screen = shot.resize((round(shot.width * screen_h / shot.height), screen_h), Image.LANCZOS)
    w, h = screen.width + bezel * 2, height
    pad = 24
    out = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    shadow = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((pad, pad + 8, pad + w, pad + h + 8), radius, fill=(0, 0, 0, 160))
    out.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(12)))
    body = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(body).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=(18, 18, 24, 255), outline=(229, 37, 42, 255), width=3)
    mask = Image.new("L", screen.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, screen.width - 1, screen.height - 1), radius - bezel, fill=255)
    body.paste(screen, (bezel, bezel), mask)
    out.alpha_composite(body, (pad, pad))
    out.save(dest)
    return out.size


def loudness(audio, seconds):
    """Per-frame loudness (0..1) of the narration, for the bubble's ring."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    samples = memoryview(raw).cast("h")
    per = 8000 // FPS
    levels = []
    for f in range(round(seconds * FPS)):
        chunk = samples[f * per:(f + 1) * per]
        rms = math.sqrt(sum(s * s for s in chunk) / len(chunk)) / 32768 if len(chunk) else 0
        levels.append(min(1.0, rms * 6))
    smooth, prev = [], 0.0
    for v in levels:  # quick attack, slower release
        prev = v if v > prev else prev * 0.82 + v * 0.18
        smooth.append(prev)
    return smooth


def bubble_frames(levels, hidden, folder, ring_only=False):
    """PNG sequence: the round presenter still with a pulsing red ring (transparent while hidden).
    With ring_only, just the ring and glow, for drawing over the lip-synced presenter clip."""
    face = Image.open(OUT / "face_anchor.jpg").convert("RGB")
    side = min(face.size)
    face = face.crop(((face.width - side) // 2, 0, (face.width + side) // 2, side))
    size, pad = BUBBLE, 18
    canvas_size = size + pad * 2
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    blank = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    for i, level in enumerate(levels):
        path = folder / f"b{i:05d}.png"
        if hidden(i / FPS):
            blank.save(path)
            continue
        zoom = 1.0 + 0.04 * (i / max(1, len(levels)))  # very slow push-in
        crop = int(face.width / zoom)
        off = (face.width - crop) // 2
        portrait = face.crop((off, off // 2, off + crop, off // 2 + crop)).resize((size, size), Image.LANCZOS)
        frame = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
        glow = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
        g = ImageDraw.Draw(glow)
        reach = 3 + level * 12
        g.ellipse((pad - reach, pad - reach, pad + size + reach, pad + size + reach), fill=(229, 37, 42, int(70 + 150 * level)))
        frame.alpha_composite(glow.filter(ImageFilter.GaussianBlur(6)))
        if ring_only:
            ImageDraw.Draw(frame).ellipse((pad, pad, pad + size - 1, pad + size - 1), fill=(0, 0, 0, 0))
        else:
            frame.paste(portrait, (pad, pad), mask)
        ring = 3 + round(level * 4)
        ImageDraw.Draw(frame).ellipse((pad - ring // 2, pad - ring // 2, pad + size + ring // 2, pad + size + ring // 2),
                                      outline=(229, 37, 42, 255), width=ring)
        frame.save(path)
    return canvas_size


def main(presenter=False):
    """presenter=True: the bubble plays out/presenter.mp4 (VEED, lip-synced to the narration), muted,
    and the result is written to out/submission_demo_presenter.mp4 instead."""
    target = OUT / ("submission_demo_presenter.mp4" if presenter else "submission_demo.mp4")
    if presenter and not (OUT / "presenter.mp4").exists():
        raise SystemExit("out/presenter.mp4 is missing: render the presenter clip in Settings first.")
    narration = OUT / "narration.mp3"
    total_narration = duration(narration)
    starts, clip_at = timeline()
    clip_len = REAL_CLIP[1] - REAL_CLIP[0]
    tmp = Path(tempfile.mkdtemp(prefix="demo_"))
    try:
        # 1. Picture: one segment per section, in narration time (the real clip is extra time inserted at clip_at).
        ends = starts[1:] + [total_narration + TAIL]
        parts = []
        for i, ((_, src, z0, z1, focus), start, end) in enumerate(zip(SECTIONS, starts, ends)):
            dest = tmp / f"s{i:02d}.mp4"
            if src is None:
                real_clip_segment(dest)
            elif src.endswith(".webm"):
                run("-ss", 1.2, "-i", A / src, "-t", end - start, "-vf", f"scale={W}:{H},fps={FPS},format=yuv420p",
                    "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", dest)
            else:
                still_segment(src, end - start, z0, z1, focus, dest)
            parts.append(dest)
        (tmp / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts))
        run("-f", "concat", "-safe", "0", "-i", tmp / "list.txt", "-c", "copy", tmp / "picture_raw.mp4")
        phone_start = next((st for (phrase, *_), st in zip(SECTIONS, starts) if phrase == PHONE_AT), None)
        if phone_start is not None and (A / "phone_push.jpg").exists():
            pw, ph = phone_frame(tmp / "phone.png")
            # Picture time: section lengths up to the phone section (the real clip segment lasts clip_len).
            t0 = sum(clip_len if src is None else end - start
                     for (_, src, *_), start, end in zip(SECTIONS, starts, ends) if start < phone_start)
            # Right side, above the presenter bubble (which keeps its place in the bottom-right corner).
            run("-i", tmp / "picture_raw.mp4", "-i", tmp / "phone.png", "-filter_complex",
                f"[0:v][1:v]overlay={W - pw - 150}:{max(0, (H - ph) // 2 - 70)}:enable='between(t,{t0},{t0 + PHONE_SECONDS})',format=yuv420p[v]",
                "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", tmp / "picture.mp4")
        else:
            shutil.copy(tmp / "picture_raw.mp4", tmp / "picture.mp4")

        # 2. Sound: narration up to the anchor line, the real clip's own audio, the rest of the narration, a short tail.
        run("-i", narration, "-ss", REAL_CLIP[0], "-t", clip_len, "-i", OUT / "brief.mp4", "-filter_complex",
            f"[0:a]atrim=0:{clip_at},asetpts=PTS-STARTPTS,aresample=44100,aformat=channel_layouts=stereo[n1];"
            f"[1:a]aresample=44100,aformat=channel_layouts=stereo,apad=whole_dur={clip_len}[c];"
            f"[0:a]atrim={clip_at},asetpts=PTS-STARTPTS,aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur={TAIL}[n2];"
            f"[n1][c][n2]concat=n=3:v=0:a=1[a]", "-map", "[a]", "-c:a", "pcm_s16le", tmp / "sound.wav")

        # 3. Presenter bubble: narration loudness on the shifted timeline, hidden while the real avatar plays.
        total = total_narration + clip_len + TAIL
        run("-i", narration, "-af", f"atrim=0:{clip_at},apad=pad_dur={clip_len}", tmp / "a1.wav")
        run("-i", narration, "-af", f"atrim={clip_at},asetpts=PTS-STARTPTS,apad=pad_dur={TAIL}", tmp / "a2.wav")
        levels = loudness(tmp / "a1.wav", clip_at + clip_len) + loudness(tmp / "a2.wav", total - clip_at - clip_len)
        hide_from, hide_to = clip_at, clip_at + clip_len
        end_card = starts[-1] + clip_len
        (tmp / "b").mkdir()
        size = bubble_frames(levels, lambda t: hide_from <= t < hide_to or t >= end_card, tmp / "b", ring_only=presenter)

        # 4. Put it together.
        margin = 22
        bx, by = W - size - margin + 18, H - size - margin - 40 + 18
        if not presenter:
            run("-i", tmp / "picture.mp4", "-framerate", FPS, "-i", tmp / "b" / "b%05d.png", "-i", tmp / "sound.wav",
                "-filter_complex", f"[0:v][1:v]overlay={bx}:{by}:shortest=1,format=yuv420p[v]",
                "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-r", FPS,
                "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", target)
        else:
            # The clip follows the narration: part 1 before the real VEED clip, part 2 shifted after it. Muted.
            pad = 18
            shift = clip_at + clip_len
            circle = (f"color=black:s={BUBBLE}x{BUBBLE},format=gray,"
                      f"geq=lum='255*lte(hypot(X-{BUBBLE / 2},Y-{BUBBLE / 2}),{BUBBLE / 2 - 1})'")
            face = f"crop=iw:iw:0:ih*0.04,scale={BUBBLE}:{BUBBLE},setsar=1,format=yuva420p"
            run("-i", tmp / "picture.mp4", "-i", OUT / "presenter.mp4", "-framerate", FPS, "-i", tmp / "b" / "b%05d.png",
                "-i", tmp / "sound.wav", "-filter_complex",
                f"[1:v]split=2[pa][pb];"
                f"{circle},split=2[m1][m2];"
                f"[pa]trim=0:{clip_at},setpts=PTS-STARTPTS,fps={FPS},{face}[a0];[a0][m1]alphamerge[p1];"
                f"[pb]trim={clip_at}:{end_card - clip_len},setpts=PTS-STARTPTS+{shift}/TB,fps={FPS},{face}[b0];[b0][m2]alphamerge[p2];"
                f"[0:v][p1]overlay={bx + pad}:{by + pad}:eof_action=pass:enable='lt(t,{clip_at})'[v1];"
                f"[v1][p2]overlay={bx + pad}:{by + pad}:eof_action=pass:enable='between(t,{shift},{end_card})'[v2];"
                f"[v2][2:v]overlay={bx}:{by}:shortest=1,format=yuv420p[v]",
                "-map", "[v]", "-map", "3:a", "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-r", FPS,
                "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"out/{target.name}: {duration(target):.1f} s")


if __name__ == "__main__":
    import sys
    main(presenter="--presenter" in sys.argv)
