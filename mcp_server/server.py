"""Stdio FastMCP server for walk2blend."""
import json
import os
import shutil
import subprocess
import sys

from mcp.server.fastmcp import FastMCP

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from walk2blend.bundle_for_colab import package_bundle  # noqa: E402
from walk2blend.colab_wait_fetch import wait_and_fetch  # noqa: E402
from walk2blend.colmap_import import import_colmap_into_layout  # noqa: E402
from walk2blend.draft_layout import draft_layout  # noqa: E402
from walk2blend.generate_textures import generate_textures  # noqa: E402
from walk2blend.mux_and_qc import mux_and_qc  # noqa: E402
from walk2blend.scan_video import scan_video  # noqa: E402
from walk2blend.validate_layout import validate_layout  # noqa: E402

mcp = FastMCP("walk2blend")


@mcp.tool()
def check_environment() -> str:
    """Check Python, Colab CLI, Blender, ffmpeg, and GPU availability."""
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
    return json.dumps(info, indent=2)


@mcp.tool()
def scan_source_video(video_path: str, out_dir: str, step_seconds: float = 1.0) -> str:
    """Probe a walkthrough video and export labeled timestamped contact sheets."""
    return json.dumps(scan_video(video_path, out_dir, step_s=step_seconds), indent=2)


@mcp.tool()
def validate_layout_path(layout_json_path: str, clearance_m: float = 0.20, samples_per_seg: int = 24) -> str:
    """Validate a metric layout JSON schema and run a full camera-path collision audit."""
    return json.dumps(validate_layout(layout_json_path, clearance_m=clearance_m, samples_per_seg=samples_per_seg), indent=2)


@mcp.tool()
def generate_office_textures(out_dir: str, carpet_tone: float = 0.41) -> str:
    """Generate seamless commercial linear grey carpet PBR maps and UI screen textures."""
    return json.dumps(generate_textures(out_dir, carpet_tone=carpet_tone), indent=2)


@mcp.tool()
def package_render_bundle(
    layout_json_path: str,
    textures_dir: str,
    assets_dir: str,
    output_zip_path: str,
    blender_script_path: str = "",
) -> str:
    """Pack build_scene_v3.py, layout JSON, textures, and GLB assets into a Colab upload zip."""
    return json.dumps(
        package_bundle(layout_json_path, textures_dir, assets_dir, output_zip_path, blender_script_path),
        indent=2,
    )


@mcp.tool()
def check_colab_status() -> str:
    """Read-only check of active Google Colab sessions and compute-unit balance."""
    colab_bin = shutil.which("colab")
    if not colab_bin:
        return json.dumps({"ok": False, "error": "colab CLI not found. Install: uv tool install google-colab-cli"})
    out = {}
    for cmd_name in ("sessions", "usage"):
        res = subprocess.run([colab_bin, cmd_name], capture_output=True, text=True, timeout=20)
        out[cmd_name] = (res.stdout + ("\n" + res.stderr if res.stderr else "")).strip()
        out[f"{cmd_name}_rc"] = res.returncode
    return json.dumps(out, indent=2)


@mcp.tool()
def fetch_colab_mp4(
    session_name: str,
    remote_mp4_path: str,
    local_out_path: str,
    expected_frames: int,
    poll_seconds: int = 25,
    max_attempts: int = 40,
    remote_frames_dir: str = "",
) -> str:
    """Poll Colab via REST (survives websocket drops) and download only once PyAV confirms all frames."""
    return json.dumps(
        wait_and_fetch(
            session_name, remote_mp4_path, local_out_path, expected_frames,
            poll_seconds=poll_seconds, max_attempts=max_attempts, remote_frames_dir=remote_frames_dir,
        ),
        indent=2,
    )


@mcp.tool()
def mux_and_qc_video(
    silent_mp4_path: str,
    output_mp4_path: str,
    qc_dir: str,
    audio_source_path: str = "",
) -> str:
    """Mux original stereo AAC audio (+faststart), run black/glitch scan, and export a 10-frame QC sheet."""
    return json.dumps(mux_and_qc(silent_mp4_path, audio_source_path, output_mp4_path, qc_dir), indent=2)


@mcp.tool()
def draft_layout_from_sheets(
    duration_s: float,
    out_path: str,
    sheet_paths_json: str = "[]",
    mode: str = "prompt",
    model: str = "gemini-2.5-flash",
) -> str:
    """Auto-draft a collision-checked layout.json from video contact sheets (zero-key prompt pack or GEMINI_API_KEY)."""
    sheets = json.loads(sheet_paths_json) if sheet_paths_json else []
    return json.dumps(draft_layout(sheets, duration_s, out_path, mode=mode, model=model), indent=2)


@mcp.tool()
def import_colmap_camera(
    images_txt_path: str,
    layout_json_path: str,
    output_json_path: str = "",
    scale: float = 1.0,
    origin_x: float = 1.4,
    origin_y: float = 0.6,
    rotate_deg: float = 0.0,
    max_keyframes: int = 48,
) -> str:
    """Convert real COLMAP 6-DoF camera poses (images.txt) into walk2blend Z-up camera keyframes."""
    return json.dumps(
        import_colmap_into_layout(
            images_txt_path, layout_json_path, output_json_path, scale,
            (origin_x, origin_y), rotate_deg, max_keyframes=max_keyframes,
        ),
        indent=2,
    )


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
