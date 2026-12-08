"""Generate the extension's narrated benchmark videos, clean WebVTT captions and narration references.

Narration is synthesized with Piper TTS using the en_US-ljspeech-high voice (trained on the public-domain
LJ Speech dataset), so the script text is the exact, authoritative transcript. Slides are drawn with
Pillow's built-in font. Requires: piper-tts, Pillow, ffmpeg on PATH.

Usage:
  python extension/tools/make_media.py --voice /path/en_US-ljspeech-high.onnx --repo-root .
"""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
GAP = 0.45  # seconds of silence after each sentence
BG, FG, ACCENT, MUTED = (250, 250, 247), (25, 30, 40), (37, 99, 235), (120, 128, 140)


def font(size: int) -> ImageFont.ImageFont:
  return ImageFont.load_default(size=size)


def slide(title: str, draw_body=None) -> Image.Image:
  img = Image.new("RGB", (W, H), BG)
  d = ImageDraw.Draw(img)
  d.text((60, 40), title, font=font(44), fill=FG)
  if draw_body:
    draw_body(d)
  return img


def bars(d, values, labels, highlight=None):
  x0, base, bw, gap, scale = 180, 620, 170, 70, 4.2
  d.line((150, base, 1150, base), fill=FG, width=3)
  d.line((150, base, 150, 170), fill=FG, width=3)
  d.text((100, base - 12), "0", font=font(26), fill=FG)
  for i, (v, lab) in enumerate(zip(values, labels)):
    x = x0 + i * (bw + gap)
    color = ACCENT if lab == highlight else (148, 163, 184)
    d.rectangle((x, base - v * scale, x + bw, base), fill=color)
    d.text((x + 30, base + 15), lab, font=font(30), fill=FG)


def boxes(d, items, y=300, active=None):
  for i, label in enumerate(items):
    x = 80 + i * 390
    outline = ACCENT if label == active else MUTED
    d.rounded_rectangle((x, y, x + 340, y + 120), radius=16, outline=outline, width=5)
    d.text((x + 24, y + 42), label, font=font(30), fill=FG)


REGIONS = (["North", "East", "South", "West"], [100, 70, 55, 40])

VIDEOS = {
  "lesson-1": {
    "app": "course-portal",
    "title": "Lesson 1: Reading bar charts",
    "ref_dir": "ext-course-portal-lesson-1",
    "sentences": [
      ("Welcome to lesson one, reading bar charts.", lambda d: d.text((60, 200), "Data Analysis Basics", font=font(36), fill=MUTED)),
      ("This chart compares sales across four regions.", lambda d: bars(d, REGIONS[1], REGIONS[0])),
      ("The tallest bar shows the North region.", lambda d: bars(d, REGIONS[1], REGIONS[0], highlight="North")),
      ("Do not start the vertical axis above zero.", lambda d: bars(d, REGIONS[1], REGIONS[0])),
      ("Starting above zero exaggerates the differences between bars.", lambda d: bars(d, REGIONS[1], REGIONS[0])),
      ("Submit the chart exercise by Friday.", lambda d: d.text((60, 300), "Chart exercise due: Friday", font=font(48), fill=ACCENT)),
    ],
  },
  "lesson-2": {
    "app": "course-portal",
    "title": "Lesson 2: Mean and median",
    "ref_dir": "ext-course-portal-lesson-2",
    "sentences": [
      ("In this lesson, we compare the mean and the median.", lambda d: d.text((60, 200), "Mean  vs  Median", font=font(48), fill=MUTED)),
      ("The median is the middle value when the data are sorted.", lambda d: d.text((60, 320), "3   5   [7]   9   11      median = 7", font=font(48), fill=FG)),
      ("Use the median when the data contain extreme outliers.", lambda d: d.text((60, 320), "3   5   7   9   250      outlier: 250", font=font(48), fill=FG)),
      ("Each quiz in this module takes about ten minutes.", lambda d: d.text((60, 320), "Quiz length: about 10 minutes", font=font(48), fill=ACCENT)),
    ],
  },
  "transfer-tutorial": {
    "app": "finance-portal",
    "title": "How to send a transfer",
    "ref_dir": "ext-finance-portal-transfer-tutorial",
    "sentences": [
      ("This video shows how to send a transfer.", lambda d: d.text((60, 200), "Fennick Bank tutorial", font=font(36), fill=MUTED)),
      ("First choose the account you want to pay from, then enter the amount.", lambda d: boxes(d, ["1  From account", "2  Amount", "Review transfer"], active="1  From account")),
      ("Select Review transfer to check the details.", lambda d: boxes(d, ["1  From account", "2  Amount", "Review transfer"], active="Review transfer")),
      ("Transfers above five thousand euros need a second confirmation in the app.", lambda d: d.text((60, 320), "Above 5,000 euros: confirm again in the app", font=font(44), fill=ACCENT)),
    ],
  },
}


def ts(seconds: float) -> str:
  ms = int(round(seconds * 1000))
  h, ms = divmod(ms, 3_600_000)
  m, ms = divmod(ms, 60_000)
  s, ms = divmod(ms, 1000)
  return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def synthesize(voice, text: str, out: Path) -> float:
  with wave.open(str(out), "wb") as wf:
    voice.synthesize_wav(text, wf)
  with wave.open(str(out), "rb") as wf:
    return wf.getnframes() / wf.getframerate()


def build(name: str, spec: dict, voice, repo: Path, tmp: Path) -> None:
  media_dir = repo / "extension" / "apps" / spec["app"] / "public" / "media"
  ref_dir = repo / "benchmarks" / "reference" / spec["ref_dir"]
  media_dir.mkdir(parents=True, exist_ok=True)
  ref_dir.mkdir(parents=True, exist_ok=True)
  work = tmp / name
  work.mkdir()
  cues, concat_audio, concat_video, t = [], [], [], 0.0
  silence = work / "silence.wav"
  subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono",
                  "-t", str(GAP), "-c:a", "pcm_s16le", str(silence)], check=True)
  for i, (text, body) in enumerate(spec["sentences"]):
    wav = work / f"s{i}.wav"
    dur = synthesize(voice, text, wav)
    png = work / f"s{i}.png"
    slide(spec["title"], body).save(png)
    cues.append((t, t + dur, text))
    concat_audio += [f"file '{wav}'", f"file '{silence}'"]
    concat_video += [f"file '{png}'", f"duration {dur + GAP:.3f}"]
    t += dur + GAP
  last_png = work / f"s{len(spec['sentences']) - 1}.png"
  concat_video.append(f"file '{last_png}'")
  (work / "audio.txt").write_text("\n".join(concat_audio) + "\n")
  (work / "video.txt").write_text("\n".join(concat_video) + "\n")
  mp4 = media_dir / f"{name}.mp4"
  subprocess.run(["ffmpeg", "-loglevel", "error", "-y",
                  "-f", "concat", "-safe", "0", "-i", str(work / "video.txt"),
                  "-f", "concat", "-safe", "0", "-i", str(work / "audio.txt"),
                  "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "25", "-tune", "stillimage",
                  "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags", "+faststart", str(mp4)], check=True)
  vtt = ["WEBVTT", ""]
  for n, (start, end, text) in enumerate(cues, 1):
    vtt += [f"cue-{n}", f"{ts(start)} --> {ts(end)}", text, ""]
  (media_dir / f"{name}.en.vtt").write_text("\n".join(vtt), encoding="utf-8")
  transcript = " ".join(text for _, _, text in cues)
  (ref_dir / "narration-transcript.txt").write_text(f"{spec['title']}\nExact narration transcript\n\n{transcript}\n", encoding="utf-8")
  (ref_dir / "provenance.txt").write_text(
    f"{spec['title']} narration reference provenance\n\n"
    "Source: Generated for the AccessGraph dataset extension by extension/tools/make_media.py.\n"
    "Narration: synthesized with Piper TTS, voice en_US-ljspeech-high (LJ Speech dataset, public domain).\n"
    "Transcript declaration: Exact narration transcript (the synthesized script text).\n"
    f"Paired video: extension/apps/{spec['app']}/public/media/{name}.mp4\n"
    "Crawler-generated: No.\nAutomatic speech recognition: No.\n\n"
    "Caption timing note: cue boundaries come from the per-sentence synthesis durations.\n"
    "Benchmark scope: semantic caption content accuracy, not timing accuracy.\n", encoding="utf-8")
  (ref_dir / "reference.json").write_text(json.dumps({
    "schema_version": "1",
    "media": {"src": f"/media/{name}.mp4"},
    "reference": {
      "kind": "narration_transcript", "language": "en", "source": "generated_tts_script",
      "exactness_claim": "Exact narration transcript", "text": transcript,
      "transcript_path": "narration-transcript.txt", "provenance_path": "provenance.txt",
    },
  }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
  print(f"{name}: {t:.1f}s, {len(cues)} cues -> {mp4.relative_to(repo)}")


def main() -> None:
  ap = argparse.ArgumentParser()
  ap.add_argument("--voice", required=True)
  ap.add_argument("--repo-root", default=".")
  args = ap.parse_args()
  from piper import PiperVoice
  voice = PiperVoice.load(args.voice)
  repo = Path(args.repo_root).resolve()
  with tempfile.TemporaryDirectory() as tmp:
    for name, spec in VIDEOS.items():
      build(name, spec, voice, repo, Path(tmp))


if __name__ == "__main__":
  main()
