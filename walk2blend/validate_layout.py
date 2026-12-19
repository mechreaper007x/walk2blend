"""Validate office layout JSON schema and run camera-path collision audit."""
import argparse
import json
import math


def point_in_rect(x, y, x1, y1, x2, y2, pad=0.0):
    return (x1 - pad) <= x <= (x2 + pad) and (y1 - pad) <= y <= (y2 + pad)


def dist_point_to_segment(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def validate_layout(layout_path: str, clearance_m: float = 0.20, samples_per_seg: int = 24):
    with open(layout_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    errors = []
    for req in ("room", "camera", "solid_blocks", "desks", "glass_partitions"):
        if req not in cfg:
            errors.append(f"Missing top-level key: {req}")
    if errors:
        return {"ok": False, "errors": errors, "collisions": []}

    rm_w = float(cfg["room"]["width_x"])
    rm_l = float(cfg["room"]["length_y"])
    kfs = cfg["camera"]["keyframes"]
    if len(kfs) < 2:
        return {"ok": False, "errors": ["Need at least 2 camera keyframes"], "collisions": []}

    obstacles = []
    for sb in cfg.get("solid_blocks", []):
        obstacles.append(("solid", sb["name"], sb["x1"], sb["y1"], sb["x2"], sb["y2"]))
    for dk in cfg.get("desks", []):
        obstacles.append(("desk", dk["id"], dk["x1"], dk["y1"], dk["x2"], dk["y2"]))
    p = cfg.get("pantry")
    if p:
        obstacles.append(("pantry", p.get("id", "P1"), p["x1"], p["y1"], p["x2"], p["y2"]))

    fixed_glass = []
    for gp in cfg.get("glass_partitions", []):
        if gp.get("type") == "fixed":
            fixed_glass.append((gp["name"], gp["p1"][0], gp["p1"][1], gp["p2"][0], gp["p2"][1]))

    collisions = []
    sampled = 0
    for i in range(len(kfs) - 1):
        t0, x0, y0, *_ = kfs[i]
        t1, x1, y1, *_ = kfs[i + 1]
        for s in range(samples_per_seg):
            u = s / samples_per_seg
            x = x0 + (x1 - x0) * u
            y = y0 + (y1 - y0) * u
            ts = t0 + (t1 - t0) * u
            sampled += 1
            if not (clearance_m <= x <= rm_w - clearance_m and clearance_m <= y <= rm_l - clearance_m):
                collisions.append({"time_s": round(ts, 2), "xy": [round(x, 2), round(y, 2)], "hit": "outer_wall"})
                continue
            for kind, name, bx1, by1, bx2, by2 in obstacles:
                if point_in_rect(x, y, bx1, by1, bx2, by2, pad=clearance_m):
                    collisions.append({"time_s": round(ts, 2), "xy": [round(x, 2), round(y, 2)], "hit": f"{kind}:{name}"})
            for gname, gx1, gy1, gx2, gy2 in fixed_glass:
                if dist_point_to_segment(x, y, gx1, gy1, gx2, gy2) < clearance_m * 0.7:
                    collisions.append({"time_s": round(ts, 2), "xy": [round(x, 2), round(y, 2)], "hit": f"glass:{gname}"})

    # Include final keyframe
    tf, xf, yf, *_ = kfs[-1]
    sampled += 1
    if not (clearance_m <= xf <= rm_w - clearance_m and clearance_m <= yf <= rm_l - clearance_m):
        collisions.append({"time_s": round(tf, 2), "xy": [round(xf, 2), round(yf, 2)], "hit": "outer_wall"})

    return {
        "ok": len(collisions) == 0,
        "room_m": [rm_w, rm_l, cfg["room"]["height_z"]],
        "keyframes": len(kfs),
        "duration_s": cfg["camera"]["duration_s"],
        "expected_frames": int(round(cfg["camera"]["duration_s"] * cfg["camera"]["fps"])),
        "sampled_points": sampled,
        "clearance_m": clearance_m,
        "collision_count": len(collisions),
        "collisions": collisions[:25],
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Validate walkthrough layout JSON and check camera collisions")
    ap.add_argument("layout", help="Path to layout JSON")
    ap.add_argument("--clearance", type=float, default=0.20, help="Camera radius clearance in meters")
    ap.add_argument("--samples", type=int, default=24, help="Samples per keyframe segment")
    args = ap.parse_args()
    res = validate_layout(args.layout, args.clearance, args.samples)
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["ok"] else 1)
