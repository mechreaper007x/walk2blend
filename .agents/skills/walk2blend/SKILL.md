---
name: walk2blend
description: >-
  Reconstructs an unfinished or raw interior walkthrough video as a clean,
  spatially locked Blender 4.2 Cycles 3D walkthrough rendered on Google Colab T4
  GPUs via `colab` CLI (zero local GPU strain, zero AI world-model drift).
  Use when turning a room/office video into a furnished 3D walkthrough, planning
  metric floorplans with collision-checked camera paths, upgrading ArchViz room
  realism, or resuming/downloading Colab Blender renders reliably.
---

# walk2blend Skill

Turn any raw indoor walkthrough video into a clean, spatially locked, PBR-lit
Blender 4.2.3 Cycles walkthrough rendered free on Google Colab T4 GPUs.

## Mandatory Order

1. Scan source video: `python ./scripts/scan_video.py "<input.mp4>" --out scan_out --step 1.0`
2. Draft & confirm metric layout JSON (see [layout_schema.md](./references/layout_schema.md)).
3. Collision-check path (`"ok": true`, `0` collisions): `python ./scripts/validate_layout.py layout.json --clearance 0.20 --samples 24`
4. Generate textures: `python ./scripts/generate_textures.py --out textures/`
5. Bundle for Colab: `python ./scripts/bundle_for_colab.py --layout layout.json --textures textures/ --assets assets/ --out bundle.zip`
6. Provision Colab T4 & render previews FIRST (see [colab_setup.md](./references/colab_setup.md)):
   ```powershell
   colab new -s wt-render --gpu T4
   colab upload -s wt-render bundle.zip /content/walkthrough_bundle.zip
   $env:MODE='preview'; $env:BUNDLE_PATH='/content/walkthrough_bundle.zip'
   colab exec -s wt-render --timeout 600 -f ./scripts/colab_runner.py
   ```
7. Inspect all preview frames visually before running the full render (`denoising_use_gpu = True` is mandatory — see [lessons_learned.md](./references/lessons_learned.md)).
8. Full resumable render: `$env:MODE='full'; $env:SAMPLES='20'; $env:ADAPT_THRESH='0.025'; $env:AO_SAMPLES='4'; $env:REBUILD_BLEND='0'; colab exec -s wt-render --timeout 600 -f ./scripts/colab_runner.py`
9. Resilient REST fetch (immune to websocket drops & partial `ffmpeg` writes): `python ./scripts/colab_wait_fetch.py --session wt-render --remote /content/walkthrough_video.mp4 --out silent.mp4 --expected-frames 1028 --frames-dir /content/walkthrough_job/out/frames`
10. Mux audio & visually inspect QC sheet: `python ./scripts/mux_and_qc.py --video silent.mp4 --audio "<source.mp4>" --out final.mp4 --qc-dir qc_out`
11. Stop the Colab VM: `colab stop -s wt-render`
