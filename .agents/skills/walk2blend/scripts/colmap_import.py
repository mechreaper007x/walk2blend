"""Import a COLMAP sparse text reconstruction (images.txt) into walk2blend layout.json camera keyframes.

Closes Issue #1: converts real 6-DoF solved camera poses (qw, qx, qy, qz, tx, ty, tz)
from COLMAP world-to-camera format into smooth metric Blender Z-up keyframes:
  [t_s, x, y, yaw_deg, pitch_deg]
where yaw_deg=0 looks North (+Y), +90 looks East (+X), 180 looks South (-Y).
"""
import argparse
import json
import math
import os


def _quat_to_rotmat(qw: float, qx: float, qy: float, qz: float):
    n = math.sqrt(qw * qw + qx * qx + qy * qy + qz * qz) or 1.0
    w, x, y, z = qw / n, qx / n, qy / n, qz / n
    return (
        (1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
        (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
        (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)),
    )


def _mat_t_vec(R, t):
    # -R^T * t -> camera center in COLMAP world coordinates
    return (
        -(R[0][0] * t[0] + R[1][0] * t[1] + R[2][0] * t[2]),
        -(R[0][1] * t[0] + R[1][1] * t[1] + R[2][1] * t[2]),
        -(R[0][2] * t[0] + R[1][2] * t[1] + R[2][2] * t[2]),
    )


def _mat_t_dir(R, v):
    # R^T * v -> direction vector from camera frame to world frame
    return (
        R[0][0] * v[0] + R[1][0] * v[1] + R[2][0] * v[2],
        R[0][1] * v[0] + R[1][1] * v[1] + R[2][1] * v[2],
        R[0][2] * v[0] + R[1][2] * v[2] + R[2][2] * v[2],
    )


def parse_colmap_images_txt(images_txt_path: str):
    """Parse COLMAP images.txt (every image has 2 lines: pose line + 2D keypoints line)."""
    if not os.path.exists(images_txt_path):
        raise FileNotFoundError(f"COLMAP images.txt not found: {images_txt_path}")
    poses = []
    with open(images_txt_path, "r", encoding="utf-8") as f:
        raw_lines = [ln.rstrip("\r\n") for ln in f if not ln.lstrip().startswith("#")]
    i = 0
    while i < len(raw_lines):
        line = raw_lines[i].strip()
        if not line:
            i += 1
            continue
        parts = line.split()
        if len(parts) < 10:
            i += 1
            continue
        qw, qx, qy, qz = map(float, parts[1:5])
        tx, ty, tz = map(float, parts[5:8])
        name = " ".join(parts[9:])
        R = _quat_to_rotmat(qw, qx, qy, qz)
        center = _mat_t_vec(R, (tx, ty, tz))
        fwd = _mat_t_dir(R, (0.0, 0.0, 1.0))
        poses.append({"name": name, "center": center, "forward": fwd})
        # Skip the paired 2D-keypoints line (even if blank!)
        i += 2
    poses.sort(key=lambda p: p["name"])
    return poses


def colmap_to_keyframes(
    poses,
    duration_s: float,
    scale: float = 1.0,
    origin_xy=(0.0, 0.0),
    rotate_deg: float = 0.0,
    z_up_mode: str = "colmap_y_down",
    max_keyframes: int = 0,
):
    """Convert parsed COLMAP poses into walk2blend [t_s, x, y, yaw_deg, pitch_deg] keyframes.

    z_up_mode:
      - 'colmap_y_down': standard OpenCV/COLMAP (X right, Y down, Z forward) -> Blender (X, Z, -Y)
      - 'blender_z_up':  already Z-up (X, Y, Z)
    """
    if not poses:
        raise ValueError("No camera poses found in images.txt")

    def to_blender(vec):
        vx, vy, vz = vec
        if z_up_mode == "colmap_y_down":
            return (vx, vz, -vy)
        return (vx, vy, vz)

    c0 = to_blender(poses[0]["center"])
    rad = math.radians(rotate_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def rot_xy(dx, dy):
        return (dx * ca - dy * sa, dx * sa + dy * ca)

    # Optionally downsample evenly while keeping first and last poses
    if max_keyframes and max_keyframes >= 2 and len(poses) > max_keyframes:
        idxs = sorted({round(k * (len(poses) - 1) / (max_keyframes - 1)) for k in range(max_keyframes)})
        sel = [poses[i] for i in idxs]
    else:
        sel = poses

    n = len(sel)
    keyframes = []
    for idx, p in enumerate(sel):
        t_s = 0.0 if n == 1 else duration_s * idx / (n - 1)
        cb = to_blender(p["center"])
        dx, dy = rot_xy((cb[0] - c0[0]) * scale, (cb[1] - c0[1]) * scale)
        x = origin_xy[0] + dx
        y = origin_xy[1] + dy

        fb = to_blender(p["forward"])
        fx, fy = rot_xy(fb[0], fb[1])
        fz = fb[2]
        horiz = math.hypot(fx, fy)
        # yaw=0 -> +Y (North), yaw=+90 -> +X (East), yaw=180 -> -Y (South)
        yaw_deg = math.degrees(math.atan2(fx, fy))
        pitch_deg = math.degrees(math.atan2(fz, max(1e-6, horiz)))
        keyframes.append([round(t_s, 3), round(x, 3), round(y, 3), round(yaw_deg, 2), round(pitch_deg, 2)])
    return keyframes


def import_colmap_into_layout(
    images_txt_path: str,
    layout_json_path: str,
    output_json_path: str = "",
    scale: float = 1.0,
    origin_xy=(1.4, 0.6),
    rotate_deg: float = 0.0,
    z_up_mode: str = "colmap_y_down",
    max_keyframes: int = 48,
):
    with open(layout_json_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    poses = parse_colmap_images_txt(images_txt_path)
    dur = float(cfg["camera"]["duration_s"])
    kfs = colmap_to_keyframes(poses, dur, scale, origin_xy, rotate_deg, z_up_mode, max_keyframes)
    cfg["camera"]["keyframes"] = kfs
    dst = output_json_path or layout_json_path
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    return {"output": dst, "poses_parsed": len(poses), "keyframes_written": len(kfs)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Import COLMAP images.txt camera poses into layout.json")
    ap.add_argument("--images-txt", required=True, help="Path to COLMAP sparse text images.txt")
    ap.add_argument("--layout", required=True, help="Input layout.json")
    ap.add_argument("--out", default="", help="Output layout.json (defaults to overwriting --layout)")
    ap.add_argument("--scale", type=float, default=1.0, help="Metric scale factor applied to COLMAP coords")
    ap.add_argument("--origin-x", type=float, default=1.4)
    ap.add_argument("--origin-y", type=float, default=0.6)
    ap.add_argument("--rotate-deg", type=float, default=0.0)
    ap.add_argument("--coord-mode", choices=["colmap_y_down", "blender_z_up"], default="colmap_y_down")
    ap.add_argument("--max-keyframes", type=int, default=48)
    args = ap.parse_args()
    print(json.dumps(import_colmap_into_layout(
        args.images_txt, args.layout, args.out, args.scale,
        (args.origin_x, args.origin_y), args.rotate_deg, args.coord_mode, args.max_keyframes,
    ), indent=2))
