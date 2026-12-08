"""Add local narration to the verified synthetic browser recording."""
from __future__ import annotations

import json
import os
import re
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg


ROOT = Path(__file__).resolve().parents[1]
CAPTURE = Path(os.environ.get("CAPTURE_DIR", "/tmp/contextcompass-final/capture"))
DESTINATION = ROOT / "dist" / "ContextCompass_System_Walkthrough.mp4"
SECONDS = 180
RATE = 48000
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def capture_lead_in(recording, first_cue):
    """Find the first caption after the blank lower bar in the browser video."""
    # Playwright may extend the last frame while encoding on close. The first
    # caption is a better sync point than the total recording duration.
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
            return max(0, (index + 1) / 25 - first_cue)
        blank_frames = blank_frames + 1 if bright_pixels < 10 else 0
    raise ValueError("Could not sync to the first on-screen caption")


def synthesize_narration(cues, output):
    """Place each line at the same time as its on-screen caption."""
    pcm = bytearray(SECONDS * RATE * 2)
    for index, (second, line) in enumerate(cues):
        clip = CAPTURE / "voice.aiff"
        subprocess.run([
            "say", "-v", os.environ.get("DEMO_VOICE", "Tara"), "-r", "154",
            "-o", str(clip), line,
        ], check=True)
        audio = subprocess.check_output([
            FFMPEG, "-v", "error", "-i", str(clip), "-ac", "1", "-ar", str(RATE),
            "-f", "s16le", "pipe:1",
        ])
        next_second = cues[index + 1][0] if index + 1 < len(cues) else SECONDS
        if len(audio) > (next_second - second) * RATE * 2:
            raise ValueError(f"Narration at {second}s overlaps the next cue")
        start = second * RATE * 2
        pcm[start:start + len(audio)] = audio

    with wave.open(str(output), "wb") as narration:
        narration.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        narration.writeframes(pcm)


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
    cues = json.loads((ROOT / "demo-cues.json").read_text())
    lead_in = capture_lead_in(recording, cues[0][0])
    if recorded - lead_in < SECONDS:
        raise ValueError("Browser capture ended before the final card")

    narration = CAPTURE / "narration.wav"
    synthesize_narration(cues, narration)
    DESTINATION.parent.mkdir(exist_ok=True)
    subprocess.run([
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{lead_in:.3f}", "-i", recording, "-i", str(narration),
        "-map", "0:v:0", "-map", "1:a:0", "-t", str(SECONDS), "-r", "30",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-af", "loudnorm=I=-17:TP=-1.5:LRA=6", "-ar", str(RATE),
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(DESTINATION),
    ], check=True)
    print(DESTINATION)


if __name__ == "__main__":
    main()
