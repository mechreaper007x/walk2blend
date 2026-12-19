"""Auto-draft a collision-checked walk2blend layout.json from video contact sheets.

Two modes:
  1. --mode prompt  (zero API keys): prints/saves a ready-to-paste vision prompt + schema + example.
  2. --mode gemini  (uses GEMINI_API_KEY env var only): sends contact sheets to Gemini Vision,
                    parses strict JSON, validates collisions, and auto-repairs colliding waypoints.
"""
import argparse
import base64
import json
import os
import re
import urllib.request

from .validate_layout import validate_layout

SCHEMA_GUIDE = """Return ONLY valid JSON matching this exact schema (metric meters, Z-up, +X=East, +Y=North, origin SW floor corner):
{
  "room": {"width_x": float, "length_y": float, "height_z": 2.75, "tile_size": 0.60},
  "solid_blocks": [{"name": str, "x1": float, "y1": float, "x2": float, "y2": float}],
  "windows_north": [{"name": str, "x1": float, "x2": float, "mullions": [float]}],
  "glass_partitions": [
    {"name": str, "p1": [float, float], "p2": [float, float], "type": "fixed"},
    {"name": str, "hinge": [float, float], "width": float, "angle_deg": float, "type": "door"}
  ],
  "desks": [{"id": str, "x1": float, "y1": float, "x2": float, "y2": float, "z_top": 0.75, "facing": "W"|"E"|"S", "device": "laptop"|"monitor"|"laptop_plant", "worker": null|"beige_woman"|"blue_shirt_man"|"dark_blue_man"|"green_redhead"}],
  "pantry": {"id": "P1", "x1": float, "y1": float, "x2": float, "y2": float, "z_top": 0.90, "sink_y": float, "coffee_y": float, "printer_y": float},
  "camera": {"eye_height_z": 1.40, "res_x": 720, "res_y": 1280, "fps": 24, "duration_s": float, "lens_mm": 16.5, "keyframes": [[t_s, x, y, yaw_deg, pitch_deg]]}
}
Rules:
- Measure room width/length by counting ceiling tiles (0.60m x 0.60m) or standard doors (~0.86-0.98m).
- Remove ALL ladders, buckets, loose wires, plaster bags, floor mats, and broken tiles — only clean furnished layout.
- Keep every camera keyframe at least 0.25m clear of walls, solid_blocks, desks, pantry, and fixed glass.
- yaw_deg: 0 = North (+Y), +90 = East (+X), 180 = South (-Y).
"""


def build_prompt(duration_s: float) -> str:
    return (
        f"You are an architectural layout engineer reconstructing a {duration_s:.2f}-second indoor walkthrough video.\n"
        "Inspect the attached timestamped contact sheet(s) carefully from 0:00 to the end.\n"
        f"{SCHEMA_GUIDE}\n"
        f"Set camera.duration_s = {duration_s:.2f} and place 10-24 smooth chronological keyframes covering the entire tour."
    )


def auto_repair_collisions(cfg: dict, clearance_m: float = 0.22, tmp_path: str = ""):
    """Nudge colliding camera waypoints slightly toward room centerline until valid (up to 6 passes)."""
    rm_w = float(cfg["room"]["width_x"])
    rm_l = float(cfg["room"]["length_y"])
    obstacles = [(s["x1"], s["y1"], s["x2"], s["y2"]) for s in cfg.get("solid_blocks", [])]
    obstacles += [(d["x1"], d["y1"], d["x2"], d["y2"]) for d in cfg.get("desks", [])]
    p = cfg.get("pantry")
    if p:
        obstacles.append((p["x1"], p["y1"], p["x2"], p["y2"]))

    kfs = cfg["camera"]["keyframes"]
    for _ in range(6):
        moved = False
        for kf in kfs:
            x, y = float(kf[1]), float(kf[2])
            nx = max(clearance_m + 0.05, min(rm_w - clearance_m - 0.05, x))
            ny = max(clearance_m + 0.05, min(rm_l - clearance_m - 0.05, y))
            for bx1, by1, bx2, by2 in obstacles:
                if (bx1 - clearance_m) <= nx <= (bx2 + clearance_m) and (by1 - clearance_m) <= ny <= (by2 + clearance_m):
                    # Push horizontally out via shortest side
                    d_left = abs(nx - (bx1 - clearance_m - 0.08))
                    d_right = abs((bx2 + clearance_m + 0.08) - nx)
                    if d_left < d_right and (bx1 - clearance_m - 0.08) >= clearance_m:
                        nx = bx1 - clearance_m - 0.08
                    elif (bx2 + clearance_m + 0.08) <= rm_w - clearance_m:
                        nx = bx2 + clearance_m + 0.08
                    else:
                        ny = max(clearance_m + 0.05, min(rm_l - clearance_m - 0.05, by1 - clearance_m - 0.08))
                    moved = True
            if nx != x or ny != y:
                kf[1], kf[2] = round(nx, 3), round(ny, 3)
                moved = True
        if not moved:
            break
    return cfg


def _call_gemini(prompt: str, image_paths: list, model: str = "gemini-2.5-flash") -> str:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError("GEMINI_API_KEY env var is not set. Use --mode prompt for zero-key drafting.")
    parts = [{"text": prompt}]
    for ip in image_paths:
        with open(ip, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        mime = "image/png" if ip.lower().endswith(".png") else "image/jpeg"
        parts.append({"inline_data": {"mime_type": mime, "data": b64}})
    body = json.dumps({
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
    }).encode("utf-8")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["candidates"][0]["content"]["parts"][0]["text"]


def _extract_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if m:
        text = m.group(1)
    return json.loads(text)


def draft_layout(sheets: list, duration_s: float, out_path: str, mode: str = "prompt", model: str = "gemini-2.5-flash"):
    prompt = build_prompt(duration_s)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    if mode == "prompt":
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(prompt)
        return {"mode": "prompt", "prompt_saved": out_path, "sheets": sheets}

    raw = _call_gemini(prompt, sheets, model=model)
    cfg = _extract_json(raw)
    cfg = auto_repair_collisions(cfg)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    audit = validate_layout(out_path, clearance_m=0.20, samples_per_seg=24)
    return {"mode": mode, "layout_saved": out_path, "audit": audit}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Auto-draft layout.json from video contact sheets")
    ap.add_argument("--sheets", nargs="+", default=[], help="Contact sheet image paths")
    ap.add_argument("--duration", type=float, required=True, help="Video duration in seconds")
    ap.add_argument("--out", required=True, help="Output prompt (.md/.txt) or layout (.json)")
    ap.add_argument("--mode", choices=["prompt", "gemini"], default="prompt")
    ap.add_argument("--model", default="gemini-2.5-flash")
    args = ap.parse_args()
    print(json.dumps(draft_layout(args.sheets, args.duration, args.out, args.mode, args.model), indent=2))
