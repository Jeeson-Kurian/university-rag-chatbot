"""Assemble the demo video from filmed shots, the voice-over and captions.

Input (from scripts/record_demo_video.py + scripts/tts_demo_video.py):
  <dir>/manifest.json, <dir>/shots/*.jpg, <dir>/audio/NN.wav (one per manifest entry)
Output:
  <dir>/Course_Compass_demo.mp4         1920x1080, for downloading and sharing
  <dir>/Course_Compass_demo_small.mp4   1280x720, small enough for a browser upload

Every shot is shown while its sentence is spoken, with the sentence as a caption.
Usage: python scripts/build_demo_video.py <dir> [--frames-only]
"""
from pathlib import Path
import json
import subprocess
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1920, 1080, 30
PAUSE = 0.45          # silence after each sentence
TITLE_SECONDS = 3.0
FONT_DIR = Path("/usr/share/fonts/opentype/inter")


def font(size, weight="Medium"):
    for name in (f"Inter-{weight}.otf", "Inter-Regular.otf"):
        path = FONT_DIR / name
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    return ImageFont.truetype("DejaVuSans.ttf", size)


def caption_text(spoken: str) -> str:
    """The narration is written for the voice (A.I., spelled-out numbers); captions use the
    usual spelling."""
    for said, shown in (("A.I.", "AI"), ("thirty thousand", "30,000"), ("page fourteen", "page 14")):
        spoken = spoken.replace(said, shown)
    return spoken


def caption(image: Image.Image, text: str) -> Image.Image:
    """The screenshot, slightly reduced, above a caption band with the spoken sentence, so
    the caption never covers the app."""
    frame = Image.new("RGB", (W, H), (16, 19, 28))
    scale = 0.84
    shot = image.resize((round(W * scale), round(H * scale)), Image.LANCZOS)
    left = (W - shot.width) // 2
    frame.paste(shot, (left, 14))
    draw = ImageDraw.Draw(frame)
    draw.rectangle([left - 2, 12, left + shot.width + 1, 14 + shot.height + 1], outline=(60, 66, 84), width=2)
    f = font(36)
    lines = textwrap.wrap(text, width=96)
    line_h = 46
    area_top = 14 + shot.height
    y = area_top + (H - area_top - line_h * len(lines)) / 2 + 2
    for line in lines:
        width = draw.textlength(line, font=f)
        draw.text(((W - width) / 2, y), line, font=f, fill=(240, 242, 247))
        y += line_h
    return frame


def card(title: str, lines: list[str], footer: str) -> Image.Image:
    image = Image.new("RGB", (W, H), (16, 19, 28))
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, W, 10], fill=(107, 79, 216))
    t = font(96, "Bold")
    draw.text((160, 250), title, font=t, fill=(255, 255, 255))
    y = 400
    for line in lines:
        draw.text((160, y), line, font=font(46), fill=(205, 210, 222))
        y += 72
    draw.text((160, H - 150), footer, font=font(34), fill=(150, 158, 176))
    return image


TITLE = card("Course Compass",
             ["Curriculum answers you can check.",
              "Ask in any language: the answer, the page that proves it,",
              "a second AI that checks it, or an honest “not in the documents”."],
             "SLAY HACKS 2026 · University of Klagenfurt curricula · student prototype")
END = card("Measured, not promised",
           ["Held-out questions (5 languages):  60% strict · 90% any language",
            "Unanswerable questions refused:  6 of 6",
            "Answers labelled “checked twice” that were right:  16 of 16",
            "Planted errors caught:  131 of 132 · false alarms 0 of 53"],
           "github.com/Jeeson-Kurian/university-rag-chatbot · live run 9, 5 Dec 2026")


def duration(wav: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(wav)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def still(png: Path, seconds: float, target: Path, fade_in=False, fade_out=False):
    vf = f"format=yuv420p,loop=-1:1,trim=duration={seconds:.3f}"
    if fade_in:
        vf += ",fade=t=in:st=0:d=0.6"
    if fade_out:
        vf += f",fade=t=out:st={max(0, seconds - 0.8):.3f}:d=0.8"
    tmp = target.with_name(target.stem + ".part.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", str(png), "-vf", vf,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-tune", "stillimage",
         "-pix_fmt", "yuv420p", "-r", str(FPS), str(tmp)])
    tmp.rename(target)


SHOT_W, SHOT_H, SHOT_X, SHOT_Y = round(W * 0.84), round(H * 0.84), (W - round(W * 0.84)) // 2, 14


def frame_overlay(text: str) -> Image.Image:
    """Dark frame with the caption below and a transparent window where the screen video plays."""
    frame = caption(Image.new("RGB", (W, H), (0, 0, 0)), text).convert("RGBA")
    hole = Image.new("RGBA", (SHOT_W, SHOT_H), (0, 0, 0, 0))
    frame.paste(hole, (SHOT_X, SHOT_Y))
    return frame


def motion(video: Path, start: float, end: float, seconds: float, overlay: Path, target: Path):
    """The screen recording from start to end, sped up if it is longer than the sentence, then
    held on its last frame until the sentence ends; captions overlaid."""
    hold = 0.8
    length = max(0.05, end - start)
    speed = max(1.0, length / max(0.5, seconds - hold))
    if speed > 8:                                   # very long waits: show only the end
        start, length, speed = end - (seconds - hold) * 8, (seconds - hold) * 8, 8.0
    played = length / speed
    # Playwright paints the 1280x720 viewport into the top-left of its 1920x1080 frame.
    graph = (f"[0:v]crop=1280:720:0:0,setpts=(PTS-STARTPTS)/{speed:.4f},fps={FPS},"
             f"scale={SHOT_W}:{SHOT_H}:flags=lanczos,"
             f"pad={W}:{H}:{SHOT_X}:{SHOT_Y}:color=0x10131c,"
             f"tpad=stop_mode=clone:stop_duration={seconds - played + 0.2:.3f},"
             f"trim=duration={seconds:.3f},setpts=PTS-STARTPTS[v];[v][1:v]overlay=0:0,format=yuv420p")
    tmp = target.with_name(target.stem + ".part.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0.0, start):.3f}", "-t", f"{length:.3f}",
         "-i", str(video), "-i", str(overlay), "-filter_complex", graph, "-an",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
         "-r", str(FPS), str(tmp)])
    tmp.rename(target)


def main():
    base = Path(sys.argv[1])
    frames_only = "--frames-only" in sys.argv
    manifest = json.loads((base / "manifest.json").read_text())
    work = base / "build"
    work.mkdir(exist_ok=True)
    frames = [("00_title", TITLE, None)]
    for i, item in enumerate(manifest, start=1):
        if item["file"] == "end_card":
            image = END.copy()      # the numbers are on the card; no caption
        else:
            image = Image.open(base / "shots" / item["file"]).convert("RGB").resize((W, H))
            image = caption(image, caption_text(item["narration"]))
        frames.append((f"{i:02d}", image, base / "audio" / f"{i:02d}.wav"))
    for name, image, _ in frames:
        image.save(work / f"{name}.png")
    if frames_only:
        print("frames in", work)
        return

    screen = base / "screen.webm"
    timeline = json.loads((base / "timeline.json").read_text()) if (base / "timeline.json").is_file() else {}
    use_motion = screen.is_file() and all("t" in m for m in manifest if m["file"] != "end_card")
    # Measured by matching each shot's screenshot against the recording: the shot's state is on
    # screen from about 1.2 s to 0.6 s before its timestamp (the recording starts a little after
    # the clock, and the timestamp is taken after the screenshot), so cut 0.8 s earlier.
    offset = float(timeline.get("offset", -0.8))
    previous_t = timeline.get("ready", 0.0) + offset
    segments, audio_parts = [], []
    for k, (name, _, wav) in enumerate(frames):
        seconds = TITLE_SECONDS if wav is None else duration(wav) + PAUSE
        if k == len(frames) - 1:
            seconds += 1.2
        segment = work / f"{name}.mp4"
        item = manifest[k - 1] if k > 0 else None
        if use_motion and item and item["file"] != "end_card":
            overlay = work / f"{name}.overlay.png"
            frame_overlay(caption_text(item["narration"])).save(overlay)
            motion(screen, previous_t, item["t"] + offset, seconds, overlay, segment)
            previous_t = item["t"] + offset
        else:
            still(work / f"{name}.png", seconds, segment, fade_in=k == 0, fade_out=k == len(frames) - 1)
        segments.append(segment)
        part = work / f"{name}.audio.wav"
        source = ["-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono"] if wav is None else ["-i", str(wav)]
        run(["ffmpeg", "-y", "-v", "error", *source, "-af", "aresample=44100,apad",
             "-t", f"{seconds:.3f}", "-ac", "1", "-ar", "44100", str(part)])
        audio_parts.append(part)
        print("segment", name, f"{seconds:.1f}s", flush=True)

    (work / "video.txt").write_text("".join(f"file '{s.name}'\n" for s in segments))
    (work / "audio.txt").write_text("".join(f"file '{a.name}'\n" for a in audio_parts))
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(work / "video.txt"),
         "-c", "copy", str(work / "video.mp4")])
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(work / "audio.txt"),
         "-c", "copy", str(work / "voice.wav")])
    final = base / "Course_Compass_demo.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(work / "video.mp4"), "-i", str(work / "voice.wav"),
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
         "-movflags", "+faststart", "-shortest", str(final)])
    small = base / "Course_Compass_demo_small.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(final), "-vf", "scale=1280:720:flags=lanczos",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-tune", "stillimage",
         "-g", "600", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "40k", "-ac", "1",
         "-movflags", "+faststart", str(small)])
    for f in (final, small):
        print(f.name, f"{f.stat().st_size / 1e6:.1f} MB", f"{duration(f):.1f}s")


if __name__ == "__main__":
    main()
