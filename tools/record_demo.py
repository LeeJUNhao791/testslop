"""Render a clearly labeled edited transcript of actual CLI output; requires Pillow."""

import json
from pathlib import Path
import subprocess
import sys
import textwrap
import time

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]


def main():
    scenes = []
    for name, expected in (("test_boundary.py", 0), ("test_literals.py", 1), ("test_hint.py", 0)):
        args = ["-B", "-I", "-m", "testslop", "check", "fixtures/corpus/" + name]
        started = time.perf_counter_ns()
        completed = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, timeout=30)
        elapsed = (time.perf_counter_ns() - started) / 1_000_000
        if completed.returncode != expected or completed.stderr:
            raise SystemExit(f"Demo command failed: {name}: {completed.stderr}")
        scenes.append({"command": ["python", *args], "executable_path_redacted": True, "cwd": ".",
                       "stdout": completed.stdout, "stderr": completed.stderr, "exit_code": completed.returncode,
                       "actual_elapsed_ms": round(elapsed, 3), "edited_display_duration_ms": 5000})
    transcript = {"label": "Edited transcript of actual CLI output, synthetic fixtures; not a terminal UI/PR/device recording",
                  "total_display_duration_ms": 15000, "scenes": scenes}
    (ROOT / "docs/demo-transcript.json").write_text(json.dumps(transcript, indent=2) + "\n", encoding="utf-8")
    candidates = [Path("C:/Windows/Fonts/consola.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")]
    font_path = next((path for path in candidates if path.exists()), None)
    font = ImageFont.truetype(str(font_path), 18) if font_path else ImageFont.load_default()
    frames = []
    for scene in scenes:
        canvas = Image.new("RGB", (1440, 900), "#101820")
        draw = ImageDraw.Draw(canvas)
        draw.text((30, 22), "TESTSLOP / EDITED TRANSCRIPT / REAL CLI / SYNTHETIC FIXTURES", font=font, fill="#69e0ac")
        draw.text((30, 54), "Edited layout + timing; not a real PR, device, or terminal-window recording.", font=font, fill="#b6c2cf")
        lines = ["$ " + " ".join(scene["command"]), "", *scene["stdout"].splitlines(), f"$ exit code: {scene['exit_code']}"]
        y = 100
        for line in lines:
            for wrapped in textwrap.wrap(line, width=124, replace_whitespace=False) or [""]:
                draw.text((30, y), wrapped, font=font, fill="#edf2f7")
                y += 25
        if y > 875:
            raise SystemExit("Demo text exceeds frame; adjust wrapping instead of hiding output.")
        frames.append(canvas)
    frames[0].save(ROOT / "docs/demo.gif", save_all=True, append_images=frames[1:], duration=5000, loop=0, optimize=False)
    examples = ROOT / "docs/examples"
    examples.mkdir(exist_ok=True)
    for name, path, expected in (("blocking", "fixtures/corpus/test_literals.py", 1), ("review", "fixtures/corpus/test_hint.py", 0),
                                 ("unsupported", "fixtures/unsupported", 2)):
        completed = subprocess.run([sys.executable, "-B", "-I", "-m", "testslop", "check", path, "--json"],
                                   cwd=ROOT, capture_output=True, text=True, timeout=30)
        if completed.returncode != expected:
            raise SystemExit("Example exit mismatch.")
        (examples / f"{name}.json").write_text(completed.stdout, encoding="utf-8")
    (examples / "blocking.md").write_text(scenes[1]["stdout"], encoding="utf-8")
    print(json.dumps(transcript, indent=2))


if __name__ == "__main__":
    main()
