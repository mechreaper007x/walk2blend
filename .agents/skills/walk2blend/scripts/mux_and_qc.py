"""Mux original stereo audio into rendered silent MP4, scan for black/glitch frames, and save 10-frame QC sheet."""
import argparse
import json
import os
import subprocess

import av
import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw


def mux_and_qc(silent_mp4: str, audio_src: str, final_mp4: str, qc_dir: str, stamps=None):
    if not os.path.exists(silent_mp4):
        raise FileNotFoundError(f"Missing rendered video: {silent_mp4}")
    os.makedirs(qc_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(final_mp4)), exist_ok=True)

    ff = imageio_ffmpeg.get_ffmpeg_exe()
    if audio_src and os.path.exists(audio_src):
        cmd = [
            ff, "-y",
            "-i", silent_mp4,
            "-i", audio_src,
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            final_mp4,
        ]
    else:
        cmd = [ff, "-y", "-i", silent_mp4, "-c", "copy", "-movflags", "+faststart", final_mp4]

    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({res.returncode}): {res.stdout[-1500:]}")

    c = av.open(final_mp4)
    vs = c.streams.video[0]
    au = c.streams.audio[0] if c.streams.audio else None
    fps = float(vs.average_rate or 24.0)
    dur = float(c.duration / 1e6) if c.duration else 0.0
    info = {
        "final_mp4": final_mp4,
        "bytes": os.path.getsize(final_mp4),
        "width": vs.width,
        "height": vs.height,
        "fps": round(fps, 3),
        "frames": vs.frames,
        "duration_s": round(dur, 3),
        "audio": {"codec": au.codec_context.name, "rate": au.rate, "channels": au.channels} if au else None,
    }
    c.close()

    cap = cv2.VideoCapture(final_mp4)
    prev_g = None
    mads, blacks = [], []
    idx = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(cv2.resize(fr, (180, 320)), cv2.COLOR_BGR2GRAY).astype(np.float32)
        if g.mean() < 15.0:
            blacks.append(idx)
        if prev_g is not None:
            mads.append((float(np.abs(g - prev_g).mean()), idx))
        prev_g = g
        idx += 1

    mad_vals = np.array([m for m, _ in mads]) if mads else np.array([0.0])
    top_spikes = sorted(mads, reverse=True)[:5]

    if not stamps:
        stamps = [round(dur * k / 9.0, 2) for k in range(10)]
        stamps[-1] = max(0.0, dur - 0.25)

    tw, th = 270, int(round(270 * (info["height"] / max(1, info["width"]))))
    tiles = []
    for ts in stamps:
        fi = max(0, min(idx - 1, int(round(ts * fps))))
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, fr = cap.read()
        if not ok:
            continue
        cv2.imwrite(os.path.join(qc_dir, f"qc_{ts:04.1f}s_f{fi+1:04d}.jpg"), fr, [int(cv2.IMWRITE_JPEG_QUALITY), 94])
        im = Image.fromarray(cv2.cvtColor(cv2.resize(fr, (tw, th)), cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, 150, 26], fill=(0, 0, 0))
        d.text((8, 6), f"t={ts:.1f}s (#{fi+1})", fill=(110, 235, 160))
        tiles.append(im)
    cap.release()

    cols = 5
    rows = max(1, (len(tiles) + cols - 1) // cols)
    sheet = Image.new("RGB", (tw * cols, th * rows), (18, 18, 22))
    for i, im in enumerate(tiles):
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet_p = os.path.join(qc_dir, "qc_sheet.jpg")
    sheet.save(sheet_p, quality=92)

    info.update({
        "frames_read": idx,
        "black_frames": blacks,
        "mad_median": round(float(np.median(mad_vals)), 2),
        "mad_p95": round(float(np.percentile(mad_vals, 95)), 2),
        "mad_max": round(float(mad_vals.max()), 2),
        "top_peaks": [{"mad": round(m, 2), "frame": fi, "time_s": round(fi / fps, 2)} for m, fi in top_spikes],
        "qc_sheet": sheet_p,
    })
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Mux audio and run QC on rendered MP4")
    ap.add_argument("--video", required=True)
    ap.add_argument("--audio", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--qc-dir", default="qc_out")
    args = ap.parse_args()
    print(json.dumps(mux_and_qc(args.video, args.audio, args.out, args.qc_dir), indent=2))
