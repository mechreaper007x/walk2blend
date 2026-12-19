# Contributing to `walk2blend`

Contributions are very welcome! High-impact areas:

1. **COLMAP / SfM Camera Importer** — import real 6-DoF solved trajectories into `WalkCam`.
2. **New Room Presets** — apartment, retail, café, studio, corridor builders matching the `layout.json` schema.
3. **Rigged Idle Characters** — optional CC0 Mixamo/GLTF animated figures.
4. **Temporal Denoising** — reduce single-frame OIDN shimmer at low sample counts.
5. **Auto-Floorplan Drafts** — VLM/depth-assisted initial `layout.json` generation.

## Local Verification
Before opening a PR, run:
```bash
python -m compileall walk2blend mcp_server
python -m walk2blend.cli validate examples/office_v3/layout.json --clearance 0.20
```
Please never commit `.mp4`, `.mov`, `.blend`, `.zip`, API keys, or OAuth tokens.
