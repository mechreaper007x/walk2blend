"""Extract metadata and labeled timestamped contact sheets from a walkthrough video."""
import argparse
import math
import os
import sys

import av
import cv2
from PIL import Image, ImageDraw


def scan_video(video_path: str, out_dir: str, step_s: float = 1.0, cols: int = 6, tile_w: int = 220):
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video not found: {video_path}")
    os.makedirs(out_dir, exist_ok=True)

    c = av.open(video_path)
    vs = c.streams.video[0]
    au = c.streams.audio[0] if c.streams.audio else None
    fps = float(vs.average_rate or 30.0)
    dur = float(c.duration / 1e6) if c.duration else 0.0
    info = {
        "path": video_path,
        "width": vs.width,
        "height": vs.height,
        "fps": round(fps, 3),
        "frames": vs.frames,
        "duration_s": round(dur, 3),
        "has_audio": au is not None,
        "audio_rate": au.rate if au else None,
        "audio_channels": au.channels if au else None,
    }
    c.close()

    cap = cv2.VideoCapture(video_path)
    if dur <= 0:
        dur = (cap.get(cv2.CAP_PROP_FRAME_COUNT) / max(1.0, cap.get(cv2.CAP_PROP_FPS)))
    tile_h = int(round(tile_w * (info["height"] / max(1, info["width"]))))

    stamps = []
    t = 0.0
    while t <= dur + 0.01:
        stamps.append(min(t, max(0.0, dur - 0.05)))
        t += step_s

    tiles = []
    for ts in stamps:
        fi = max(0, int(round(ts * fps)))
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, fr = cap.read()
        if not ok:
            continue
        rgb = cv2.cvtColor(cv2.resize(fr, (tile_w, tile_h)), cv2.COLOR_BGR2RGB)
        im = Image.fromarray(rgb)
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, 92, 22], fill=(0, 0, 0))
        d.text((6, 4), f"{ts:04.1f}s", fill=(255, 255, 255))
        tiles.append((ts, im))
    cap.release()

    per_sheet = cols * 4
    sheets = []
    for si in range(0, len(tiles), per_sheet):
        batch = tiles[si : si + per_sheet]
        rows = math.ceil(len(batch) / cols)
        sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (18, 18, 22))
        for i, (_, im) in enumerate(batch):
            sheet.paste(im, ((i % cols) * tile_w, (i // cols) * tile_h))
        t0, t1 = batch[0][0], batch[-1][0]
        sp = os.path.join(out_dir, f"scan_{t0:04.1f}_{t1:04.1f}s.jpg")
        sheet.save(sp, quality=92)
        sheets.append(sp)

    info["sheets"] = sheets
    info["samples"] = len(tiles)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Scan video into timestamped contact sheets")
    ap.add_argument("video", help="Input video path")
    ap.add_argument("--out", default="scan_out", help="Output directory")
    ap.add_argument("--step", type=float, default=1.0, help="Seconds between samples")
    ap.add_argument("--cols", type=int, default=6)
    ap.add_argument("--tile-width", type=int, default=220)
    args = ap.parse_args()
    import json
    print(json.dumps(scan_video(args.video, args.out, args.step, args.cols, args.tile_width), indent=2))
