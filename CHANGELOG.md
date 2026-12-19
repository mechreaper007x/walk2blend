# Changelog

## v0.2.0 — 2026-12-20
- **1-click Google Colab T4 notebook** (`notebooks/walk2blend_demo.ipynb`) + **Open in Colab** README badge
- **`walk2blend draft`** (`walk2blend/draft_layout.py`): auto-draft `layout.json` from video contact sheets via zero-key prompt pack or `GEMINI_API_KEY` Vision + automatic waypoint collision repair
- **`walk2blend colmap`** (`walk2blend/colmap_import.py`): closes Issue `#1` by converting COLMAP sparse `images.txt` 6-DoF poses directly into Blender Z-up keyframes
- **Dynamic generalized `build_scene_v3.py`**: derives North window wall stubs, baseboards, outlets, cove soffits, ceiling fixtures, pantry seams, and preview shots from any room dimensions in `layout.json`
- **Second built-in preset**: `examples/studio_apartment/layout.json` (collision-checked, `0` hits)
- **FastMCP server upgraded to 10 tools** (`draft_layout_from_sheets`, `import_colmap_camera` added)
- **CI expanded** to validate both presets, COLMAP round-trip conversion, auto-repair collision logic, and notebook JSON

## v0.1.0 — 2026-12-20
- Initial public release of `walk2blend` (CLI + Blender 4.2 Cycles v3 builder + Colab T4 GPU OIDN runner + REST poller + Skill + FastMCP server)
