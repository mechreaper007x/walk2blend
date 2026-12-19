"""Generate seamless perspective-free commercial linear grey carpet PBR maps + screen UI textures."""
import argparse
import json
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw


def _synth_tile(seed: int, tile_px: int, base_val: float, tone_shift: float):
    r = np.random.default_rng(seed)
    cols_w = r.normal(0.0, 1.0, (16, 48)).astype(np.float32)
    cols_w = cv2.resize(cols_w, (tile_px, tile_px), interpolation=cv2.INTER_CUBIC)
    cols_w = cv2.GaussianBlur(cols_w, (1, 35), 0.0)
    cols_m = r.normal(0.0, 1.0, (48, 170)).astype(np.float32)
    cols_m = cv2.resize(cols_m, (tile_px, tile_px), interpolation=cv2.INTER_LINEAR)
    cols_m = cv2.GaussianBlur(cols_m, (1, 15), 0.0)
    cols_f = r.normal(0.0, 1.0, (tile_px, tile_px)).astype(np.float32)
    cols_f = cv2.GaussianBlur(cols_f, (1, 7), 0.0)
    acc = np.zeros((tile_px, tile_px), dtype=np.float32)
    for _ in range(95):
        x = int(r.integers(0, tile_px - 6))
        bw = int(r.integers(4, 18))
        y = int(r.integers(0, tile_px - 30))
        bh = int(r.integers(35, 190))
        acc[y : min(tile_px, y + bh), x : min(tile_px, x + bw)] += float(r.uniform(-0.20, 0.24))
    acc = cv2.GaussianBlur(acc, (3, 13), 0.0)
    raw = 0.42 * cols_w + 0.34 * cols_m + 0.14 * cols_f
    raw = (raw - raw.mean()) / (raw.std() + 1e-6)
    pile = cv2.GaussianBlur(r.normal(0.0, 0.025, (tile_px, tile_px)).astype(np.float32), (1, 3), 0.0)
    return np.clip(base_val + 0.125 * raw + acc + tone_shift + pile, 0.16, 0.68)


def _make_dashboard_ui(path: str, w: int = 640, h: int = 400, dark: bool = True):
    bg = (24, 28, 36) if dark else (244, 246, 250)
    card = (34, 40, 52) if dark else (255, 255, 255)
    bar = (18, 22, 28) if dark else (230, 234, 240)
    fg = (210, 220, 235) if dark else (45, 55, 72)
    muted = (92, 104, 124) if dark else (160, 170, 185)
    acc1, acc2, acc3 = (72, 152, 248), (74, 196, 156), (242, 172, 74)
    im = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w, 34], fill=bar)
    for cx, col in [(18, (235, 92, 84)), (32, (242, 188, 72)), (46, (82, 196, 118))]:
        d.ellipse([cx - 4, 12, cx + 4, 20], fill=col)
    d.rectangle([0, 34, 118, h], fill=bar)
    for i in range(7):
        y = 56 + i * 32
        d.rounded_rectangle([16, y, 96, y + 12], radius=4, fill=acc1 if i == 1 else muted)
    for i, col in enumerate([acc1, acc2, acc3]):
        x1 = 138 + i * 160
        d.rounded_rectangle([x1, 52, x1 + 144, 128], radius=8, fill=card)
        d.rounded_rectangle([x1 + 14, 68, x1 + 78, 78], radius=3, fill=muted)
        d.rounded_rectangle([x1 + 14, 90, x1 + 110, 110], radius=4, fill=col)
    d.rounded_rectangle([138, 146, 466, 378], radius=8, fill=card)
    for gx in range(166, 456, 36):
        h_bar = 45 + ((gx * 17) % 140)
        d.rounded_rectangle([gx, 344 - h_bar, gx + 20, 344], radius=3, fill=acc1 if (gx // 36) % 2 == 0 else acc2)
    d.rounded_rectangle([484, 146, 622, 378], radius=8, fill=card)
    for i in range(6):
        y = 166 + i * 32
        d.rounded_rectangle([498, y, 606, y + 10], radius=3, fill=fg if i % 2 == 0 else muted)
        d.rounded_rectangle([498, y + 14, 560, y + 20], radius=2, fill=muted)
    im.save(path)


def generate_textures(out_dir: str, carpet_tone: float = 0.41):
    os.makedirs(out_dir, exist_ok=True)
    size, tile = 1024, 512
    grid = np.zeros((size, size), dtype=np.float32)
    grid[0:tile, 0:tile] = _synth_tile(101, tile, carpet_tone, -0.015)
    grid[0:tile, tile:size] = _synth_tile(202, tile, carpet_tone, 0.018)
    grid[tile:size, 0:tile] = _synth_tile(303, tile, carpet_tone, 0.012)
    grid[tile:size, tile:size] = _synth_tile(404, tile, carpet_tone, -0.018)
    for pos in (0, 511, 512, 1023):
        grid[pos, :] *= 0.78
        grid[:, pos] *= 0.78

    rgb = np.stack([
        np.clip(grid * 0.985 * 255.0, 0, 255),
        np.clip(grid * 0.995 * 255.0, 0, 255),
        np.clip(grid * 1.020 * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)
    Image.fromarray(rgb, mode="RGB").save(os.path.join(out_dir, "carpet_linear_grey_v3.png"))

    rng = np.random.default_rng(1337)
    bump = (grid - grid.min()) / (grid.max() - grid.min() + 1e-6)
    tuft = cv2.GaussianBlur(rng.normal(0.0, 0.11, (size, size)).astype(np.float32), (1, 3), 0.0)
    bump = np.clip(0.32 + 0.45 * bump + tuft, 0.0, 1.0)
    for pos in (0, 511, 512, 1023):
        bump[pos, :] = 0.05
        bump[:, pos] = 0.05
    Image.fromarray((bump * 255.0).astype(np.uint8), mode="L").save(os.path.join(out_dir, "carpet_bump_v3.png"))

    rough = np.clip(0.95 - (grid - 0.18) * 0.34, 0.78, 0.98)
    Image.fromarray((rough * 255.0).astype(np.uint8), mode="L").save(os.path.join(out_dir, "carpet_rough_v3.png"))

    _make_dashboard_ui(os.path.join(out_dir, "ui_laptop.png"), dark=False)
    _make_dashboard_ui(os.path.join(out_dir, "ui_monitor.png"), dark=True)

    plcd = Image.new("RGB", (256, 128), (18, 28, 44))
    pd = ImageDraw.Draw(plcd)
    pd.rectangle([0, 0, 256, 26], fill=(32, 82, 148))
    pd.rounded_rectangle([18, 40, 82, 108], radius=8, fill=(44, 148, 214))
    pd.rounded_rectangle([96, 40, 160, 108], radius=8, fill=(56, 168, 124))
    pd.rounded_rectangle([174, 40, 238, 108], radius=8, fill=(62, 74, 96))
    plcd.save(os.path.join(out_dir, "ui_printer_lcd.png"))

    files = sorted(os.listdir(out_dir))
    return {"out_dir": out_dir, "files": {fn: os.path.getsize(os.path.join(out_dir, fn)) for fn in files}}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Generate v3 carpet PBR maps and screen UI textures")
    ap.add_argument("--out", required=True, help="Output textures directory")
    ap.add_argument("--carpet-tone", type=float, default=0.41)
    args = ap.parse_args()
    print(json.dumps(generate_textures(args.out, args.carpet_tone), indent=2))
