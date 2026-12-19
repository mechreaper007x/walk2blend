"""Unified command-line interface for walk2blend."""
import argparse
import json
import os
import shutil
import subprocess
import sys


def _cmd_env(_args):
    info = {
        "python": sys.executable,
        "colab_cli": shutil.which("colab"),
        "blender_on_path": shutil.which("blender"),
        "uv": shutil.which("uv"),
    }
    try:
        import imageio_ffmpeg
        info["ffmpeg"] = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:
        info["ffmpeg"] = f"missing ({e})"
    try:
        nv = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=5,
        )
        info["gpu"] = nv.stdout.strip() if nv.returncode == 0 else None
    except Exception:
        info["gpu"] = None
    print(json.dumps(info, indent=2))


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="walk2blend",
        description="Spatially locked Blender 4.2 Cycles walkthroughs rendered free on Google Colab T4.",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("env", help="Check local Python, Colab CLI, ffmpeg, Blender, and GPU")

    p_scan = sub.add_parser("scan", help="Extract timestamped contact sheets from source video")
    p_scan.add_argument("video")
    p_scan.add_argument("--out", default="scan_out")
    p_scan.add_argument("--step", type=float, default=1.0)

    p_val = sub.add_parser("validate", help="Validate layout JSON schema and camera collision clearance")
    p_val.add_argument("layout")
    p_val.add_argument("--clearance", type=float, default=0.20)
    p_val.add_argument("--samples", type=int, default=24)

    p_tex = sub.add_parser("textures", help="Generate seamless linear grey carpet PBR maps + UI screens")
    p_tex.add_argument("--out", required=True)
    p_tex.add_argument("--carpet-tone", type=float, default=0.41)

    p_bun = sub.add_parser("bundle", help="Pack Blender script, layout, textures, and GLBs into Colab zip")
    p_bun.add_argument("--layout", required=True)
    p_bun.add_argument("--textures", default="")
    p_bun.add_argument("--assets", default="")
    p_bun.add_argument("--script", default="")
    p_bun.add_argument("--out", required=True)

    p_fet = sub.add_parser("fetch", help="Poll Colab over REST and download PyAV-verified MP4")
    p_fet.add_argument("--session", required=True)
    p_fet.add_argument("--remote", required=True)
    p_fet.add_argument("--out", required=True)
    p_fet.add_argument("--expected-frames", type=int, required=True)
    p_fet.add_argument("--poll-seconds", type=int, default=25)
    p_fet.add_argument("--max-attempts", type=int, default=40)
    p_fet.add_argument("--frames-dir", default="")

    p_qc = sub.add_parser("qc", help="Mux original audio, scan black/glitch frames, export QC sheet")
    p_qc.add_argument("--video", required=True)
    p_qc.add_argument("--audio", default="")
    p_qc.add_argument("--out", required=True)
    p_qc.add_argument("--qc-dir", default="qc_out")

    p_dr = sub.add_parser("draft", help="Auto-draft layout.json (prompt pack or Gemini Vision + auto-repair)")
    p_dr.add_argument("--sheets", nargs="*", default=[])
    p_dr.add_argument("--duration", type=float, required=True)
    p_dr.add_argument("--out", required=True)
    p_dr.add_argument("--mode", choices=["prompt", "gemini"], default="prompt")
    p_dr.add_argument("--model", default="gemini-2.5-flash")

    p_cm = sub.add_parser("colmap", help="Import COLMAP sparse images.txt camera poses into layout.json")
    p_cm.add_argument("--images-txt", required=True)
    p_cm.add_argument("--layout", required=True)
    p_cm.add_argument("--out", default="")
    p_cm.add_argument("--scale", type=float, default=1.0)
    p_cm.add_argument("--origin-x", type=float, default=1.4)
    p_cm.add_argument("--origin-y", type=float, default=0.6)
    p_cm.add_argument("--rotate-deg", type=float, default=0.0)
    p_cm.add_argument("--coord-mode", choices=["colmap_y_down", "blender_z_up"], default="colmap_y_down")
    p_cm.add_argument("--max-keyframes", type=int, default=48)

    args = ap.parse_args(argv)
    if args.cmd == "env":
        _cmd_env(args)
    elif args.cmd == "scan":
        from .scan_video import scan_video
        print(json.dumps(scan_video(args.video, args.out, step_s=args.step), indent=2))
    elif args.cmd == "validate":
        from .validate_layout import validate_layout
        res = validate_layout(args.layout, clearance_m=args.clearance, samples_per_seg=args.samples)
        print(json.dumps(res, indent=2))
        raise SystemExit(0 if res["ok"] else 1)
    elif args.cmd == "textures":
        from .generate_textures import generate_textures
        print(json.dumps(generate_textures(args.out, carpet_tone=args.carpet_tone), indent=2))
    elif args.cmd == "bundle":
        from .bundle_for_colab import package_bundle
        print(json.dumps(package_bundle(args.layout, args.textures, args.assets, args.out, args.script), indent=2))
    elif args.cmd == "fetch":
        from .colab_wait_fetch import wait_and_fetch
        print(json.dumps(wait_and_fetch(
            args.session, args.remote, args.out, args.expected_frames,
            poll_seconds=args.poll_seconds, max_attempts=args.max_attempts, remote_frames_dir=args.frames_dir,
        ), indent=2))
    elif args.cmd == "qc":
        from .mux_and_qc import mux_and_qc
        print(json.dumps(mux_and_qc(args.video, args.audio, args.out, args.qc_dir), indent=2))
    elif args.cmd == "draft":
        from .draft_layout import draft_layout
        print(json.dumps(draft_layout(args.sheets, args.duration, args.out, args.mode, args.model), indent=2))
    elif args.cmd == "colmap":
        from .colmap_import import import_colmap_into_layout
        print(json.dumps(import_colmap_into_layout(
            args.images_txt, args.layout, args.out, args.scale,
            (args.origin_x, args.origin_y), args.rotate_deg, args.coord_mode, args.max_keyframes,
        ), indent=2))


if __name__ == "__main__":
    main()
