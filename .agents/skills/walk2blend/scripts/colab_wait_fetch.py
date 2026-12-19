"""Resilient REST poller for Colab MP4 outputs — immune to websocket drops and partial ffmpeg writes."""
import argparse
import os
import posixpath
import shutil
import subprocess
import time

import av


def wait_and_fetch(
    session: str,
    remote_mp4: str,
    local_out: str,
    expected_frames: int,
    poll_seconds: int = 25,
    max_attempts: int = 40,
    remote_frames_dir: str = "",
):
    colab_bin = shutil.which("colab")
    if not colab_bin:
        raise FileNotFoundError("colab CLI not found on PATH. Install with: uv tool install google-colab-cli")

    os.makedirs(os.path.dirname(os.path.abspath(local_out)), exist_ok=True)
    remote_dir = posixpath.dirname(remote_mp4) or "/content"
    remote_name = posixpath.basename(remote_mp4)

    for attempt in range(1, max_attempts + 1):
        ls_res = subprocess.run([colab_bin, "ls", "-s", session, remote_dir], capture_output=True, text=True)
        if ls_res.returncode == 0 and remote_name in ls_res.stdout:
            dl = subprocess.run([colab_bin, "download", "-s", session, remote_mp4, local_out], capture_output=True, text=True)
            if dl.returncode == 0 and os.path.exists(local_out):
                sz = os.path.getsize(local_out)
                try:
                    c = av.open(local_out)
                    vs = c.streams.video[0]
                    nf = vs.frames
                    dur = float(c.duration / 1e6) if c.duration else 0.0
                    c.close()
                    if expected_frames <= 0 or nf == expected_frames:
                        return {
                            "ok": True,
                            "local_out": local_out,
                            "bytes": sz,
                            "frames": nf,
                            "duration_s": round(dur, 3),
                            "attempts": attempt,
                        }
                    print(f"[{attempt}] {remote_name} present ({sz:,} bytes, {nf}/{expected_frames} frames) — waiting...", flush=True)
                except Exception as e:
                    print(f"[{attempt}] {remote_name} still encoding ({sz:,} bytes: {e})", flush=True)
        elif remote_frames_dir and (attempt == 1 or attempt % 4 == 0):
            rf = subprocess.run([colab_bin, "ls", "-s", session, remote_frames_dir], capture_output=True, text=True)
            flines = [ln.strip() for ln in rf.stdout.splitlines() if ln.strip().startswith("frame_")]
            print(f"[{attempt}] frames={len(flines)} last={flines[-1] if flines else 'none'}", flush=True)
        time.sleep(poll_seconds)

    raise RuntimeError(f"Timed out waiting for complete {remote_mp4} ({expected_frames} frames)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Poll Colab via REST and download verified MP4")
    ap.add_argument("--session", required=True)
    ap.add_argument("--remote", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--expected-frames", type=int, required=True)
    ap.add_argument("--poll-seconds", type=int, default=25)
    ap.add_argument("--max-attempts", type=int, default=40)
    ap.add_argument("--frames-dir", default="")
    args = ap.parse_args()
    import json
    print(json.dumps(wait_and_fetch(
        args.session, args.remote, args.out, args.expected_frames,
        args.poll_seconds, args.max_attempts, args.frames_dir
    ), indent=2))
