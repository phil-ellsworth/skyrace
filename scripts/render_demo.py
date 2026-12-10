"""Render the README demo: GIF + MP4 of the sample replay, and stills of the key moments.

    uv run --no-project --with playwright python scripts/render_demo.py

Needs ffmpeg and a Playwright Chromium (`uvx playwright install chromium-headless-shell`).
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "img"
STILLS = [("lead", "Photo finish"), ("descent", "on final"), ("intercept", "25 nm apart"),
          ("landed", "wins the race"), ("final", None)]


def chrome():
    """An already-installed headless Chromium, so a Playwright version bump doesn't force a download."""
    if os.environ.get("SKYRACE_CHROME"):
        return os.environ["SKYRACE_CHROME"]
    cache = Path.home() / "Library/Caches/ms-playwright"
    found = sorted(cache.glob("chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell"))
    return str(found[-1]) if found else None


def ffmpeg():
    return shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"


def settle(page, timeout=6.0):
    end = time.time() + timeout
    page.wait_for_timeout(60)
    while page.evaluate("window.skyrace.busy()") and time.time() < end:
        page.wait_for_timeout(50)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", help="render this replay file instead of the bundled sample")
    ap.add_argument("--dur", type=float, default=22, help="seconds of playback before the final card")
    ap.add_argument("--fps", type=int, default=12)
    ap.add_argument("--size", default="1280x800")
    ap.add_argument("--port", type=int, default=8899)
    a = ap.parse_args()
    w, h = map(int, a.size.split("x"))
    OUT.mkdir(parents=True, exist_ok=True)
    cmd = ["replay", str(Path(a.file).resolve())] if a.file else ["demo"]
    replay = f"data/{Path(a.file).name}" if a.file else "replays/sample-race.json"
    srv = subprocess.Popen([sys.executable, "-m", "skyrace", *cmd, "--port", str(a.port)], cwd=ROOT,
                           stdout=subprocess.DEVNULL)
    frames = Path(tempfile.mkdtemp(prefix="skyrace-frames-"))
    try:
        time.sleep(1)
        url = f"http://127.0.0.1:{a.port}/?replay={replay}&render=1&dur={a.dur}"
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=chrome())
            page = browser.new_page(viewport={"width": w, "height": h})
            page.goto(url)
            page.wait_for_function("window.skyrace && window.skyrace.total()")
            total = page.evaluate("window.skyrace.total()")
            events = page.evaluate("window.skyrace.events()")
            n = int(total * a.fps)
            for k in range(n + 1):
                page.evaluate(f"window.skyrace.seek({k / a.fps})")
                settle(page)
                page.screenshot(path=frames / f"{k:04d}.png")
            for i, (name, needle) in enumerate(STILLS, 1):
                at = total if needle is None else next(t for t, text in events if needle in text) + 0.5
                page.evaluate(f"window.skyrace.seek({at})")
                settle(page)
                page.screenshot(path=OUT / f"still-{i}-{name}.png")
            fin = browser.new_page(viewport={"width": w, "height": h})
            fin.goto(url)
            fin.wait_for_function("window.skyrace && window.skyrace.total()")
            fin.evaluate("window.skyrace.finish(0)")
            settle(fin)
            fin_total = fin.evaluate("window.skyrace.finishTotal()")
            fin_frames = frames / "finish"
            fin_frames.mkdir()
            for k in range(int(fin_total / 1000 * a.fps) + 1):
                fin.evaluate(f"window.skyrace.finish({k * 1000 / a.fps})")
                fin.screenshot(path=fin_frames / f"{k:04d}.png")
            mobile = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            mobile.goto(url)
            mobile.wait_for_function("window.skyrace && window.skyrace.total()")
            at = next(t for t, text in events if "25 nm apart" in text) + 0.5
            mobile.evaluate(f"window.skyrace.seek({at})")
            settle(mobile)
            mobile.screenshot(path=OUT / "mobile.png")
            browser.close()
        pattern = str(frames / "%04d.png")
        run = lambda *args: subprocess.run([ffmpeg(), "-loglevel", "error", "-y", *args], check=True)
        run("-framerate", str(a.fps), "-i", pattern, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24",
            "-movflags", "+faststart", str(OUT / "demo.mp4"))
        gif_filter = (f"fps={min(a.fps, 10)},scale=960:-1:flags=lanczos,split[a][b];"
                      "[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle")
        run("-framerate", str(a.fps), "-i", pattern, "-vf", gif_filter, str(OUT / "demo.gif"))
        fin_pattern = str(frames / "finish" / "%04d.png")
        run("-framerate", str(a.fps), "-i", fin_pattern, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24",
            "-movflags", "+faststart", str(OUT / "finish.mp4"))
        run("-framerate", str(a.fps), "-i", fin_pattern, "-vf", gif_filter.replace("scale=960", "scale=800"), str(OUT / "finish.gif"))
        stills = [str(OUT / f"still-{i}-{name}.png") for i, (name, _) in enumerate(STILLS, 1)]
        inputs = [x for s in stills for x in ("-i", s)]
        run(*inputs, "-filter_complex",
            "".join(f"[{i}:v]scale=480:-1[s{i}];" for i in range(len(stills))) +
            "".join(f"[s{i}]" for i in range(len(stills))) + f"hstack=inputs={len(stills)}", str(OUT / "strip.png"))
    finally:
        srv.terminate()
        shutil.rmtree(frames, ignore_errors=True)
    for f in ("demo.gif", "demo.mp4", "finish.gif", "finish.mp4", "strip.png"):
        print(f"{OUT / f}: {(OUT / f).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
