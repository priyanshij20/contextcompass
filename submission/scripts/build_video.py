"""Export the verified synthetic browser recording for a manual voiceover."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import imageio_ffmpeg


ROOT = Path(__file__).resolve().parents[1]
CAPTURE = Path(os.environ.get("CAPTURE_DIR", "/tmp/contextcompass-final/capture"))
DESTINATION = ROOT / "dist" / "ContextCompass_System_Walkthrough.mp4"
SECONDS = 180
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def capture_lead_in(recording):
    """Find the sync marker in the lower bar one second into the demo."""
    # Playwright may extend the last frame while encoding on close. The first
    # marker is a better sync point than the total recording duration.
    frames = subprocess.check_output([
        FFMPEG, "-v", "error", "-i", recording, "-t", "10",
        "-vf", "crop=1200:72:200:826,fps=25,scale=300:18,format=gray",
        "-f", "rawvideo", "pipe:1",
    ])
    frame_size = 300 * 18
    blank_frames = 0
    for index, start in enumerate(range(0, len(frames), frame_size)):
        bright_pixels = sum(pixel > 110 for pixel in frames[start:start + frame_size])
        if 35 < bright_pixels < 1000 and blank_frames >= 10:
            return max(0, (index + 1) / 25 - 1)
        blank_frames = blank_frames + 1 if bright_pixels < 10 else 0
    raise ValueError("Could not find the browser capture sync marker")


def main():
    capture = json.loads((CAPTURE / "capture.json").read_text())
    if capture["mode"] != "deterministic" or not capture["synthetic"] or capture["modelRequests"]:
        raise ValueError("Expected an isolated deterministic demo with synthetic inputs")
    recording = capture["rawVideo"]
    inspection = subprocess.run([FFMPEG, "-i", recording], capture_output=True, text=True).stderr
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", inspection)
    if not duration:
        raise ValueError("Could not read browser capture duration")
    recorded = int(duration[1]) * 3600 + int(duration[2]) * 60 + float(duration[3])
    lead_in = capture_lead_in(recording)
    if recorded - lead_in < SECONDS:
        raise ValueError("Browser capture ended before the final card")

    DESTINATION.parent.mkdir(exist_ok=True)
    subprocess.run([
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{lead_in:.3f}", "-i", recording,
        "-map", "0:v:0", "-an", "-t", str(SECONDS), "-r", "30",
        "-vf", "crop=1600:822:0:0,pad=1600:900:0:0:color=0x16223b",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(DESTINATION),
    ], check=True)
    print(DESTINATION)


if __name__ == "__main__":
    main()
