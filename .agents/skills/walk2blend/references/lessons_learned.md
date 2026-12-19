# Hard-Won Lessons & Measured Colab T4 Benchmarks

1. **Critical 6.6× Speed Fix (`denoising_use_gpu = True`):**
   - Blender 4.2 defaults `OPENIMAGEDENOISE` to **CPU** — on Colab's 2 vCPUs at `720×1280`, that blew frame times up to **`24.0 s/frame`** (~6.8 hours!).
   - Setting `scene.cycles.denoiser = "OPENIMAGEDENOISE"` **plus** `scene.cycles.denoising_use_gpu = True` runs OIDN on CUDA directly on the T4:
     | Config (`OPTIX`, `adaptive=0.025–0.03`) | Steady `s/f` | 1,028 frames |
     | :--- | :---: | :---: |
     | `720×1280 @ 24` CPU OIDN | `24.0s` | `~411 min` |
     | `720×1280 @ 24` GPU OIDN | `3.66s` | `~63 min` |
     | `720×1280 @ 20` GPU OIDN (v2) | `3.24s` | `~55.6 min` |
     | `720×1280 @ 20` GPU OIDN + AO=4 + `FOG_GLOW` (v3) | `4.42s` | `~75 min` |
     | `720×1280 @ 16` GPU OIDN | `2.80s` | `~48 min` |
     | `540×960 @ 20` GPU OIDN | `1.87s` | `~32 min` |
   - Note: `denoiser = "OPTIX"` failed on Colab driver `580.82.07` (`Failed to create OptiX denoiser`); use **`OPTIX` raytracing + `OPENIMAGEDENOISE` with `denoising_use_gpu = True`**.

2. **`colab exec` Default 30s Timeout & Websocket Drops:**
   - Always pass `--timeout 600` (default `30s` drops during `tar -xf` or shader compilation).
   - After ~60–70 minutes, the CLI websocket can throw `RuntimeError: Connection was lost.` **even while the Colab VM keeps running happily.** Never restart immediately — use `colab ls -s <session> /content/...` (REST, unaffected by busy kernel/websocket) and `scripts/colab_wait_fetch.py`!

3. **Never Trust First `colab download` During `ffmpeg -preset slow`:**
   - Encoding `1,028` JPEGs on 2 Colab vCPUs takes ~90–120s. `colab ls` shows the file immediately while `ffmpeg` is still writing bytes (`5.5 MB → 12.2 MB → 16.0 MB → 23.35 MB`). Always verify `frames == expected_frames` with `PyAV` before muxing (`colab_wait_fetch.py` handles this automatically).

4. **Photoreal Material Traps:**
   - PolyHaven `painted_concrete` at 42% mix looks like distressed/peeling warehouse concrete; blend **~18% (`Factor = 0.82`)** with clean cool-grey and lower normal strength to `0.09` for modern freshly-painted plaster.
   - Oblique perspective crops of carpet look blurry/tilted with green cast; synthesize straight multi-scale cool-slate `0.60×0.60 m` tiles aligned to the ceiling grid.
   - Blender `ShaderNodeTexImage` with `Generated` coords reads `(X, Y)` by default — for vertical monitors/laptops/LCDs, route `SeparateXYZ → CombineXYZ(X, Z, 0)` (or `(Y, Z, 0)` for `+X`-facing panels).
   - Avoid `bpy.ops.object.shade_smooth()` on flat architectural beveled boxes (causes pillow shading); restrict smoothing to curved props/chairs.

5. **3D Character Generation (`Hunyuan3D-2` if regenerating):**
   - Pin `transformers==4.49.0`, `diffusers==0.32.2`, `huggingface_hub<1.0`; install `xatlas`, `kornia`, `pymeshlab`.
   - `shape_pipe.to("cuda:0")` mutates in-place and returns `None`.
   - Generated `.glb` characters face `-Y` in Blender Z-up (`rot_z_deg = 180.0 - chair_yaw`).

6. **Honest Methodology Limits:**
   - Hand-keyframed camera paths are smooth architectural recreations, not pixel-locked COLMAP 6-DoF phone-shake tracks.
   - Single-frame OIDN at `20` samples can leave faint shimmer on smooth metallic gradients in motion.
