# Changelog

## v0.1.0 — 2026-12-20
- Initial public release of `walk2blend`:
  - Unified CLI (`walk2blend env|scan|validate|textures|bundle|fetch|qc`)
  - Blender 4.2.3 Cycles photoreal office builder (`build_scene_v3.py`) with CC0 PolyHaven 2K PBR fetch, corner AO, cove LED soffits, sculpted ergonomic mesh chairs, hero multi-part pantry, UI screen textures, and `FOG_GLOW` glare
  - Google Colab T4 runner with `OPTIX` + **GPU `OPENIMAGEDENOISE`** (6.6× speedup over CPU default)
  - Resilient REST MP4 poller (`colab_wait_fetch.py`) with PyAV frame-count validation
  - Auto-discovered AI Agent Skill (`.agents/skills/walk2blend/SKILL.md`)
  - FastMCP Stdio Server (`mcp_server/server.py`) with 8 tools
  - Verified self-contained office example (`examples/office_v3/`) with 0 camera collisions across 553 sampled points
