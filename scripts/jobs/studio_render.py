#!/usr/bin/env python3
"""Creative studio worker (ADR-0183). Run python3 -IB studio_render.py SOURCE OUT.

Run in the disposable offline studio sandbox. Requires FFmpeg, FFprobe, Pillow
and a system bold font. OUT is a fresh private directory with an optional
request.json. Only result.json marks a complete render. Never log media data.
"""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, ImageStat


THUMB = (1280, 720)
MIB = 1024 * 1024
MAX_PAUSES = 2000
FONTS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
)


# --- Bounded, local-only decoding --------------------------------------------
class Movie:
    def __init__(self, path: Path):
        self.deadline = time.monotonic() + 900
        # Pin the demuxer before probing. An extension alone could hide a
        # playlist referencing other files. The manager supplies one mount.
        with path.open("rb") as stream:
            header = stream.read(8)
        if header[:4] == b"\x1aE\xdf\xa3":
            demuxer = "matroska"
        elif header[4:] in (b"ftyp", b"wide", b"moov", b"mdat", b"free", b"skip"):
            demuxer = "mov"
        else:
            raise ValueError("format")
        self.source = ["-protocol_whitelist", "file", "-f", demuxer, "-threads", "2",
                       "-i", str(path.resolve(strict=True))]
        metadata = self.probe(self.source)
        streams = metadata["streams"]
        video = next(s for s in streams if s["codec_type"] == "video"
                     and not s.get("disposition", {}).get("attached_pic"))
        self.audio = any(s["codec_type"] == "audio" for s in streams)
        self.duration = float(video.get("duration") or metadata["format"]["duration"])
        self.width, self.height = int(video["width"]), int(video["height"])
        if not (0 < self.duration <= 7200 and 1 <= self.width <= 8192
                and 1 <= self.height <= 8192 and self.width * self.height <= 18_000_000):
            raise ValueError("limits")
        rotation = next((s["rotation"] for s in video.get("side_data_list", []) if "rotation" in s), 0)
        if int(rotation) % 180 == 90:
            self.width, self.height = self.height, self.width

    def run(self, args, *, diagnostics=False):
        # Diagnostics from FFmpeg can include the source title and paths.
        # Keep them in memory only for silence detection. No shell is used.
        result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE if diagnostics else subprocess.DEVNULL,
                                timeout=self.deadline - time.monotonic(), check=True,
                                env={"PATH": os.defpath, "LC_ALL": "C"})
        return result.stderr if diagnostics else result.stdout

    def probe(self, source):
        return json.loads(self.run([
            "ffprobe", "-v", "error", "-of", "json", "-show_entries",
            "format=duration:stream=codec_type,width,height,duration:stream_disposition=attached_pic:stream_side_data=rotation",
            *source,
        ]))

    def decode(self, *output, start=0.0, diagnostics=False):
        return self.run([
            "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-n",
            "-v", "info" if diagnostics else "error", "-filter_threads", "2",
            "-filter_complex_threads", "2", "-ss", f"{start:.6f}", *self.source,
            *output,
        ], diagnostics=diagnostics)

    def pauses(self):
        if not self.audio:
            return []
        log = self.decode("-map", "0:a:0", "-vn", "-af",
                          "asetpts=PTS-STARTPTS,silencedetect=n=-38dB:d=1.2",
                          "-f", "null", "-", diagnostics=True)
        spans = []
        start = None
        # Never treat a tag containing the words "silence_start" as a cue.
        events = re.findall(rb"(?m)^\[silencedetect @ [^\]\n]+\] silence_(start|end): ([0-9.e+-]+)", log)
        for kind, raw in events:
            t = round(min(self.duration, max(0.0, float(raw))), 3)
            if kind == b"start":
                start = t
            elif start is not None:
                if t - start >= 1.19:
                    spans.append({"start": start, "end": t})
                start = None
                if len(spans) == MAX_PAUSES:
                    break
        return spans

    def frames(self):
        # Pick one good candidate per third. Penalize near-duplicates across
        # thirds while retaining a valid fallback for slides and still footage.
        selected = []
        previous = []
        for third in range(3):
            candidates = []
            for step in (0.13, 0.39, 0.61, 0.87):
                second = round(self.duration * (third + step) / 3, 3)
                if not candidates and not selected and self.duration < 1:
                    second = 0.0
                raw = self.decode("-map", "0:V:0", "-frames:v", "1", "-vf",
                                  "scale=1440:1080:force_original_aspect_ratio=decrease",
                                  "-c:v", "png", "-threads", "2", "-f", "image2pipe", "pipe:1", start=second)
                if not raw:
                    continue
                with Image.open(io.BytesIO(raw)) as frame:
                    image = frame.convert("RGB")
                gray = image.convert("L").resize((192, 108))
                edges = gray.filter(ImageFilter.FIND_EDGES).crop((1, 1, 191, 107))
                stats = ImageStat.Stat(gray)
                detail = min(ImageStat.Stat(edges).mean[0], 38)
                light = abs(stats.mean[0] - 128) / 8
                diversity = min((ImageStat.Stat(ImageChops.difference(gray, old)).mean[0]
                                 for old in previous), default=0)
                quality = detail + stats.stddev[0] / 2 - light + min(20, diversity)
                candidates.append((quality, second, image, gray))
            if not candidates:
                if not selected:
                    raise ValueError("no frames")
                selected.append(selected[-1])
                continue
            quality, second, image, gray = max(candidates, key=lambda item: item[0])
            previous.append(gray)
            selected.append((quality, second, image))
        return selected

    def short(self, out, start, end):
        # Preserve the whole frame. A blurred extension is preferable to
        # cropping out hands, side-by-side speakers or a demonstration.
        filters = (
            "[0:V:0]fps=30:round=up,split=2[a][b];"
            "[a]scale=108:192:force_original_aspect_ratio=increase,crop=108:192,"
            "gblur=sigma=6,eq=brightness=-0.16,scale=720:1280,setsar=1[bg];"
            "[b]scale=720:1280:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2:shortest=1,format=yuv420p[vertical]"
        )
        self.decode("-t", f"{end-start:.6f}", "-filter_complex", filters,
                    "-map", "[vertical]", "-map", "0:a:0?", "-map_metadata", "-1",
                    "-map_chapters", "-1", "-c:v", "libx264", "-threads", "2",
                    "-preset", "veryfast", "-crf", "20", "-maxrate", "8M", "-bufsize", "12M",
                    "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
                    "-movflags", "+faststart", str(out), start=start)
        if not 0 < out.stat().st_size <= 70 * MIB:
            raise ValueError("clip size")
        clip = self.probe(["-protocol_whitelist", "file", "-f", "mov", "-i", str(out)])
        if not any(s.get("width") == 720 and s.get("height") == 1280 for s in clip["streams"]):
            raise ValueError("empty clip")


def choose_window(duration, frames, pauses):
    """Prefer a sharp moment in a continuous, audible passage between pauses."""
    if duration <= 30:
        return 0.0, duration
    best = None
    for quality, second, _ in frames:
        start = min(duration - 30, max(0.0, second - 12))
        end = start + 30
        # When close, prefer starting after a pause and ending before one.
        for gap in pauses:
            if start <= gap["end"] <= min(start + 3, second):
                start = gap["end"]
            if max(end - 3, second) <= gap["start"] <= end:
                end = gap["start"]
        quiet = sum(max(0.0, min(p["end"], end) - max(p["start"], start)) for p in pauses)
        score = quality - 4 * quiet
        if best is None or score > best[0]:
            best = score, round(start, 3), round(end, 3)
    return best[1], best[2]


# --- Cover design ------------------------------------------------------------
def title_mask(text, width, height):
    """Fit the complete title, including long words, into the design's safe area."""
    font = next((ImageFont.truetype(path, 112) for path in FONTS if Path(path).is_file()), None)
    if not font:
        font = ImageFont.load_default()
        text = text.encode("latin-1", "replace").decode("latin-1")
    # Try multiple line breaks and maximize the resulting type size.
    best = None
    for count in range(1, 6):
        line_width = max(font.getlength("W") * 4, font.getlength(text) / count)
        lines, line = [], ""
        for word in text.split():
            trial = (line + " " + word).strip()
            if line and font.getlength(trial) > line_width:
                lines.append(line)
                line = ""
            for char in (" " if line else "") + word:
                if line and font.getlength(line + char) > line_width:
                    lines.append(line)
                    line = ""
                line += char
        lines.append(line)
        block = "\n".join(lines)
        draw = ImageDraw.Draw(Image.new("L", (1, 1)))
        x, y, right, bottom = draw.multiline_textbbox((0, 0), block, font=font, spacing=8)
        w, h = max(1, right - x), max(1, bottom - y)
        scale = min(width / w, height / h, 108 / max(1, font.getbbox("A")[3] - font.getbbox("A")[1]))
        if best is None or scale > best[0]:
            best = (scale, block, x, y, w, h)
    scale, block, x, y, w, h = best
    mask = Image.new("L", (w, h))
    ImageDraw.Draw(mask).multiline_text((-x, -y), block, font=font, fill=255, spacing=8)
    return mask.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)


def cover(image, variant, title):
    """Use a side title, a lower-third or an angled editorial panel."""
    canvas = ImageOps.fit(image, THUMB, method=Image.Resampling.LANCZOS)
    if image.width / image.height < 1.35:
        canvas = ImageEnhance.Brightness(canvas.filter(ImageFilter.GaussianBlur(34))).enhance(0.55)
        photo = ImageOps.contain(image, THUMB, method=Image.Resampling.LANCZOS)
        offset = (0.84, 0.5, 0.16)[variant] if title else 0.5
        canvas.paste(photo, (int((1280 - photo.width) * offset), 0))
    canvas = ImageEnhance.Color(canvas).enhance((1.1, 0.85, 1.22)[variant])
    canvas = ImageEnhance.Contrast(canvas).enhance((1.04, 1.14, 1.07)[variant])
    if not title:
        return canvas
    if variant == 2:
        overlay = Image.new("RGBA", THUMB)
        draw = ImageDraw.Draw(overlay)
        draw.polygon([(707, 0), (1280, 0), (1280, 720), (547, 720)], fill="#092024e6")
        draw.line([(707, 0), (547, 720)], fill="#76f5bf", width=9)
        canvas.paste(overlay, mask=overlay)
        mask = title_mask(title, 520, 465)
        x, y = 696, (720 - mask.height) // 2
        ink = "#acffde"
    else:
        bottom = variant == 1
        length = 720 if bottom else 1280
        alpha = bytes(int(234 * max(0, 1 - (i / length) ** 2 * 1.6)) for i in range(length))
        fade = Image.frombytes("L", (1, length) if bottom else (length, 1),
                               alpha[::-1] if bottom else alpha).resize(THUMB)
        canvas.paste("#080b16", (0, 0, *THUMB), fade)
        mask = title_mask(title, 1140 if bottom else 635, 270 if bottom else 440)
        x, y = (68, 650 - mask.height) if bottom else (72, (720 - mask.height) // 2)
        ink = "#ffda59" if bottom else "#ffffff"
        ImageDraw.Draw(canvas).rectangle((x, y - 36, x + 120, y - 26), fill=ink if bottom else "#55d4ff")
    canvas.paste("#020513", (x + 3, y + 4, x + 3 + mask.width, y + 4 + mask.height), mask)
    canvas.paste(ink, (x, y, x + mask.width, y + mask.height), mask)
    return canvas


# --- Render into the caller's private staging directory ----------------------
def render(source: Path, out: Path):
    if source.is_symlink() or not source.is_file() or out.is_symlink() or not out.is_dir():
        raise ValueError("paths")
    request = out / "request.json"
    if any(p != request or p.is_symlink() or not p.is_file() or p.stat().st_size > 8192
           for p in out.iterdir()):
        raise ValueError("workspace")
    title = json.loads(request.read_bytes()).get("title", "") if request.exists() else ""
    if not isinstance(title, str) or len(title) > 72:
        raise ValueError("title")
    title = " ".join(title.split())
    movie = Movie(source)
    pauses = movie.pauses()
    frames = movie.frames()
    start, end = choose_window(movie.duration, frames, pauses)
    for index, (_, _, image) in enumerate(frames):
        path = out / f"thumb-{index+1}.jpg"
        cover(image, index, title).save(path, "JPEG", quality=92, optimize=True)
        if path.stat().st_size > 4 * MIB:
            raise ValueError("thumbnail size")
    movie.short(out / "short.mp4", start, end)
    with (out / "cuts.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["start_s", "end_s", "duration_s", "reason"])
        for p in pauses:
            writer.writerow([p["start"], p["end"], round(p["end"] - p["start"], 3), "silence"])
    result = {"duration": movie.duration, "width": movie.width, "height": movie.height,
              "audio": movie.audio, "frames": [t for _, t, _ in frames], "pauses": pauses,
              "short": {"start": start, "end": end}}
    temp = out / ".result.tmp"
    temp.write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
    temp.rename(out / "result.json")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        source_arg, out_arg = sys.argv[1:]
        render(Path(source_arg), Path(out_arg).absolute())
    except Exception:
        # No exception strings, stack traces, filenames or embedded media tags.
        sys.exit(1)
