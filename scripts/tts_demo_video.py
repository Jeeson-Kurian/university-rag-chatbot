"""Voice-over for the demo video: one WAV per shot from manifest.json, with Piper (open-source
neural text-to-speech, runs offline). Usage: python scripts/tts_demo_video.py <dir> <voice.onnx>"""
from pathlib import Path
import json
import subprocess
import sys

out = Path(sys.argv[1])
voice = sys.argv[2]
audio = out / "audio"
audio.mkdir(exist_ok=True)
for i, item in enumerate(json.loads((out / "manifest.json").read_text()), start=1):
    target = audio / f"{i:02d}.wav"
    subprocess.run([sys.executable, "-m", "piper", "-m", voice, "-f", str(target)],
                   input=item["narration"].encode("utf-8"), check=True)
    print("voice", target.name, flush=True)
