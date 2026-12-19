"""Remote Colab runner: installs Blender 4.2.3, builds scene, runs preview stills OR full resumable render + MP4 encode.

Pass mode via env vars when invoking via `colab exec --timeout 600 -s <session> -f colab_runner.py`:
  BUNDLE_PATH=/content/walkthrough_bundle.zip
  MODE=preview | full
  SAMPLES=20 (full) or 32 (preview)
  ADAPT_THRESH=0.025
  AO_SAMPLES=4
  RES_X=720  RES_Y=1280  FPS=24
  REBUILD_BLEND=1
  OUT_MP4=/content/walkthrough_video.mp4
"""
import json
import os
import subprocess
import time

WORKDIR = os.environ.get("WORKDIR", "/content/walkthrough_job")
BUNDLE = os.environ.get("BUNDLE_PATH", "/content/walkthrough_bundle.zip")
BLENDER_VER = os.environ.get("BLENDER_VER", "4.2.3")
BLENDER_BIN = f"/content/blender-{BLENDER_VER}-linux-x64/blender"
OUT_DIR = os.path.join(WORKDIR, "out")
FRAMES_DIR = os.path.join(OUT_DIR, "frames")
BLEND_PATH = os.path.join(OUT_DIR, "scene.blend")
MODE = os.environ.get("MODE", "preview")
SAMPLES = int(os.environ.get("SAMPLES", "32" if MODE == "preview" else "20"))
ADAPT_THRESH = float(os.environ.get("ADAPT_THRESH", "0.025"))
AO_SAMPLES = int(os.environ.get("AO_SAMPLES", "8" if MODE == "preview" else "4"))
RES_X = int(os.environ.get("RES_X", "720"))
RES_Y = int(os.environ.get("RES_Y", "1280"))
REBUILD = os.environ.get("REBUILD_BLEND", "1") == "1"
FETCH_PH = os.environ.get("FETCH_PH", "1")
OUT_MP4 = os.environ.get("OUT_MP4", "/content/walkthrough_video.mp4")

os.makedirs(FRAMES_DIR, exist_ok=True)


def run(cmd, check=True):
    print(f"$ {cmd}", flush=True)
    res = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if res.stdout:
        print(res.stdout.rstrip(), flush=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {cmd}")
    return res


if not os.path.exists(BLENDER_BIN):
    tar_p = f"/content/blender-{BLENDER_VER}-linux-x64.tar.xz"
    url = f"https://download.blender.org/release/Blender4.2/blender-{BLENDER_VER}-linux-x64.tar.xz"
    run(f"curl -sS -L --fail --retry 3 -o {tar_p} {url}")
    run(f"tar -xf {tar_p} -C /content")
    os.remove(tar_p)

run("which ffmpeg >/dev/null 2>&1 || (apt-get update -qq && apt-get install -y -qq ffmpeg)", check=False)
run("ldconfig -p | grep -q libXi.so.6 || (apt-get update -qq && apt-get install -y -qq libxi6 libxrender1 libxxf86vm1 libxfixes3 libgl1 libxkbcommon0 libsm6)", check=False)

if REBUILD or not os.path.exists(BLEND_PATH):
    if not os.path.exists(BUNDLE):
        raise FileNotFoundError(f"Missing bundle: {BUNDLE}")
    run(f"unzip -o -q {BUNDLE} -d {WORKDIR}")
    builder_mode = "preview" if MODE == "preview" else "build_only"
    cmd = [
        BLENDER_BIN, "--background",
        "--python", os.path.join(WORKDIR, "build_scene_v3.py"),
        "--",
        "--layout", os.path.join(WORKDIR, "layout.json"),
        "--assets", os.path.join(WORKDIR, "assets"),
        "--tex", os.path.join(WORKDIR, "textures"),
        "--out", OUT_DIR,
        "--mode", builder_mode,
        "--samples", str(SAMPLES),
        "--fetch_ph", FETCH_PH,
        "--save_blend", BLEND_PATH,
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    lines = []
    for line in proc.stdout:
        lines.append(line)
        if any(k in line for k in ("[PolyHaven]", "[Cycles]", "[Saved]", "[PreviewV3]", "Error", "Traceback")):
            print(line.rstrip(), flush=True)
    proc.wait()
    if proc.returncode != 0:
        print("".join(lines[-40:]), flush=True)
        raise RuntimeError(f"Builder exited {proc.returncode}")

if MODE == "preview":
    print("[PREVIEW_COMPLETE]", flush=True)
    raise SystemExit(0)

# Full resumable render using GPU OIDN (6.6x faster than CPU OIDN on Colab T4!)
with open(os.path.join(WORKDIR, "layout.json"), "r", encoding="utf-8") as f:
    cfg = json.load(f)
fps = int(cfg["camera"]["fps"])
expected_frames = int(round(cfg["camera"]["duration_s"] * fps))

render_py = os.path.join(WORKDIR, "render_all_job.py")
with open(render_py, "w", encoding="utf-8") as f:
    f.write(f"""
import os, time, bpy

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "GPU"
scene.cycles.samples = {SAMPLES}
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = {ADAPT_THRESH}
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
scene.cycles.denoising_use_gpu = True
scene.render.use_persistent_data = True
scene.cycles.max_bounces = 6
scene.cycles.diffuse_bounces = 3
scene.cycles.glossy_bounces = 3
scene.cycles.transmission_bounces = 4
scene.cycles.transparent_max_bounces = 4
scene.cycles.sample_clamp_indirect = 6.0

for mat in bpy.data.materials:
    if mat.use_nodes and mat.node_tree:
        for n in mat.node_tree.nodes:
            if n.type == "AMBIENT_OCCLUSION":
                n.samples = {AO_SAMPLES}

scene.render.resolution_x = {RES_X}
scene.render.resolution_y = {RES_Y}
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 94

prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.refresh_devices()
chosen = "CPU"
for dt in ("OPTIX", "CUDA"):
    devs = prefs.get_devices_for_type(dt)
    if devs:
        prefs.compute_device_type = dt
        for d in prefs.devices:
            d.use = (d.type == dt)
        chosen = dt
        break
print(f"[Cycles] backend={{chosen}} denoiser=OIDN_GPU res={RES_X}x{RES_Y} samples={SAMPLES} adapt={ADAPT_THRESH} ao={AO_SAMPLES}", flush=True)

fdir = "{FRAMES_DIR}"
os.makedirs(fdir, exist_ok=True)
end_f = scene.frame_end
t0 = time.time()
done_new = 0
skipped = 0
for fi in range(1, end_f + 1):
    out_p = os.path.join(fdir, f"frame_{{fi:04d}}.jpg")
    if os.path.exists(out_p) and os.path.getsize(out_p) > 2000:
        skipped += 1
        continue
    tf = time.time()
    scene.frame_set(fi)
    scene.render.filepath = out_p
    bpy.ops.render.render(write_still=True)
    done_new += 1
    dt = time.time() - tf
    if done_new in (1, 2, 5, 10) or fi % 25 == 0 or fi == end_f:
        el = time.time() - t0
        avg = el / done_new
        rem = (end_f - fi) * avg
        print(f"[FRAME] {{fi}}/{{end_f}} | last={{dt:.2f}}s | avg={{avg:.2f}}s/f | elapsed={{el/60:.1f}}m | eta={{rem/60:.1f}}m", flush=True)

print(f"[RENDER_DONE] new={{done_new}} skipped={{skipped}} total={{done_new+skipped}}/{{end_f}} elapsed={{(time.time()-t0)/60:.2f}}m", flush=True)
""")

log_path = os.path.join(OUT_DIR, "render_full.log")
with open(log_path, "w", encoding="utf-8") as lf:
    proc = subprocess.Popen(
        [BLENDER_BIN, "--background", BLEND_PATH, "--python", render_py],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
    )
    for line in proc.stdout:
        lf.write(line)
        if any(k in line for k in ("[Cycles]", "[FRAME]", "[RENDER_DONE]", "Error:", "Traceback", "CUDA error", "Failed to create")):
            print(line.rstrip(), flush=True)
    proc.wait()

if proc.returncode != 0:
    raise RuntimeError(f"Blender exited {proc.returncode}; check {log_path}")

frames = sorted([f for f in os.listdir(FRAMES_DIR) if f.startswith("frame_") and f.endswith(".jpg") and os.path.getsize(os.path.join(FRAMES_DIR, f)) > 2000])
print(f"[VERIFY] Valid frames: {len(frames)}/{expected_frames}", flush=True)
if len(frames) == expected_frames:
    cmd = (
        f"ffmpeg -y -framerate {fps} -start_number 1 -i {FRAMES_DIR}/frame_%04d.jpg "
        f"-c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -movflags +faststart {OUT_MP4}"
    )
    run(cmd)
    print(f"[MP4_READY] {OUT_MP4} ({os.path.getsize(OUT_MP4):,} bytes)", flush=True)
