<div align="center">

# walk2blend

**Turn any raw indoor walkthrough video into a spatially locked, photoreal Blender 4.2 Cycles walkthrough — rendered `$0` free on Google Colab T4 GPUs.**

Zero drifting desks. Zero swimming carpet. Zero hallucinated ladders. Zero duplicate people.

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/mechreaper007x/walk2blend/blob/main/notebooks/walk2blend_demo.ipynb)
[![CI](https://github.com/mechreaper007x/walk2blend/actions/workflows/ci.yml/badge.svg)](https://github.com/mechreaper007x/walk2blend/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Blender 4.2 Cycles](https://img.shields.io/badge/Blender-4.2.3%20Cycles-orange.svg)](https://www.blender.org/)
[![Google Colab T4](https://img.shields.io/badge/Render-Colab%20T4%20Free-yellow.svg)](https://colab.research.google.com/)
[![MCP Server](https://img.shields.io/badge/MCP-FastMCP%20Ready-blueviolet.svg)](mcp_server/server.py)
[![Agent Skill](https://img.shields.io/badge/AI%20Skill-SKILL.md-0ea5e9.svg)](.agents/skills/walk2blend/SKILL.md)
[![GitHub Stars](https://img.shields.io/github/stars/mechreaper007x/walk2blend?style=social)](https://github.com/mechreaper007x/walk2blend)

<br>

![walk2blend pipeline progression: 2D Blockout to Blender v2 to Blender v3 to Hero Pantry](docs/assets/hero_strip.jpg)

</div>

---

## Live Output Demo

<p align="center">
  <img src="docs/assets/walkthrough_demo.gif" width="270" alt="walk2blend 42.8s walkthrough loop (720x1280 @ 24fps rendered on free Colab T4)">
</p>

<p align="center">
  <sub>Full <strong>42.83s</strong> walkthrough (<code>1,028</code> frames, <code>720×1280 @ 24 fps</code>, stereo AAC) — <strong>100% deterministic 3D geometry</strong> rendered on a single free-tier Google Colab T4 GPU.</sub>
</p>

---

## Why `walk2blend` instead of AI video / world models?

Video diffusion and world models look flashy in 3-second clips — then collapse on real 40-second indoor walkthroughs:

| Failure Mode | AI Video / World Models | `walk2blend` (Blender 4.2 Cycles) |
| :--- | :---: | :---: |
| Desks sliding / carpet swimming | Common | **Impossible** (static metric geometry + `Object`-mapped PBR) |
| Hallucinated ladders / debris left behind | Frequent | **Zero** (built from clean spec) |
| Glass slicing through printers / walls | Frequent | **Zero** (real tempered glass IOR & reflections) |
| Duplicate / morphing workers | Common | **Zero** (locked `.glb` meshes) |
| Full 43s walkthrough cost | Paid API credits | **`$0`** (free Colab T4 via `google-colab-cli`) |
| Tweak one chair or camera turn | Re-roll entire video | Edit `layout.json`, re-render only what changed |

---

## The 6.6× Colab T4 Discovery (`denoising_use_gpu = True`)

If you render Blender 4.2 Cycles headless on a free Google Colab T4, **one missing boolean makes it 6.6× slower**: Blender defaults `OPENIMAGEDENOISE` to CPU — and free Colab only gives you **2 vCPUs**.

Setting `scene.cycles.denoising_use_gpu = True` moves OIDN onto CUDA while keeping `OPTIX` raytracing:

| Config (`OPTIX`, `adaptive=0.025–0.03`) | Steady `s/frame` | 1,028 frames (42.8s) |
| :--- | :---: | :---: |
| `720×1280 @ 24` — CPU OIDN *(default trap)* | `24.0s` | `~411 min` |
| `720×1280 @ 24` — **GPU OIDN** | **`3.66s`** | `~63 min` |
| `720×1280 @ 20` — **GPU OIDN** *(v2)* | **`3.24s`** | `~55.6 min` |
| `720×1280 @ 20` — **GPU OIDN + AO=4 + `FOG_GLOW`** *(v3)* | **`4.42s`** | `~75 min` |
| `720×1280 @ 16` — **GPU OIDN** | **`2.80s`** | `~48 min` |
| `540×960 @ 20` — **GPU OIDN** | **`1.87s`** | `~32 min` |

*(Also note: `denoiser = "OPTIX"` failed on Colab driver `580.82.07`; `OPTIX` raytracing + `OPENIMAGEDENOISE` GPU is the rock-solid combo.)*

---

## Architecture

```mermaid
flowchart LR
    A["Raw Video (.mp4/.mov)"] --> B["walk2blend scan<br/>(contact sheets)"]
    B --> C["Metric layout.json<br/>+ 2D floorplan"]
    C --> D["walk2blend validate<br/>(0 collisions)"]
    D --> E["walk2blend textures<br/>(linear carpet + UI)"]
    E --> F["walk2blend bundle<br/>(~17 MB zip)"]
    F --> G["Colab T4 (colab_runner.py)<br/>Blender 4.2.3 + PolyHaven 2K<br/>OPTIX + GPU OIDN"]
    G --> H["walk2blend fetch<br/>(REST poller + PyAV verify)"]
    H --> I["walk2blend qc<br/>(Audio mux + glitch scan)"]
```

### Real Showcase: Planning → v2 → v3 Photoreal Upgrade

<details>
<summary><strong>View 2D Floorplan, Blockout Storyboard & v2 vs v3 Comparison</strong></summary>

![Verified 2D Floorplan](docs/assets/floorplan.png)

![8-Panel First-Person Blockout Storyboard](docs/assets/storyboard.png)

![v2 vs v3 Photoreal Upgrade](docs/assets/v2_vs_v3.jpg)

</details>

---

## 3 Ways to Use `walk2blend`

### 0. Zero-Install 1-Click Trial (Google Colab T4)
Click the **Open in Colab** badge at the top of this page to launch [notebooks/walk2blend_demo.ipynb](notebooks/walk2blend_demo.ipynb) — renders photoreal Blender 4.2.3 previews of either `office_v3` or `studio_apartment` on a free T4 in ~70 seconds with zero local install.

### 1. Standalone CLI
```bash
git clone https://github.com/mechreaper007x/walk2blend.git
cd walk2blend
pip install -e .
uv tool install google-colab-cli
colab sessions  # one-time Google sign-in in your terminal
```

Run the pipeline step by step:
```bash
# 1. Inspect source video frames & metadata
walk2blend scan input.mp4 --out scan_out --step 1.0

# 1b. Auto-draft layout.json from contact sheets (zero-key prompt pack, or --mode gemini with GEMINI_API_KEY)
walk2blend draft --sheets scan_out/scan_*.jpg --duration 42.84 --out draft_prompt.md --mode prompt
# Optional: import real COLMAP 6-DoF camera tracking instead of manual keyframes
walk2blend colmap --images-txt sparse/0/images.txt --layout examples/office_v3/layout.json --out layout.json

# 2. Validate layout JSON & check camera collisions (0 collisions required)
walk2blend validate examples/office_v3/layout.json --clearance 0.20

# 3. Synthesize seamless neutral carpet PBR maps + dashboard UI textures
walk2blend textures --out work_tex/

# 4. Pack scene + layout + textures + optional GLBs into ~17 MB zip
walk2blend bundle \
  --layout examples/office_v3/layout.json \
  --textures examples/office_v3/textures \
  --assets examples/office_v3/assets \
  --out bundle.zip

# 5. Render previews FIRST on Colab T4 (~1-3 min)
colab new -s wt-render --gpu T4
colab upload -s wt-render bundle.zip /content/walkthrough_bundle.zip
MODE=preview BUNDLE_PATH=/content/walkthrough_bundle.zip colab exec -s wt-render --timeout 600 -f walk2blend/colab_runner.py

# 6. Full resumable render (720x1280 @ 20 spp, GPU OIDN, FOG_GLOW)
MODE=full SAMPLES=20 ADAPT_THRESH=0.025 AO_SAMPLES=4 REBUILD_BLEND=0 \
  colab exec -s wt-render --timeout 600 -f walk2blend/colab_runner.py

# 7. Resilient REST download (survives websocket drops & partial ffmpeg writes!)
walk2blend fetch --session wt-render --remote /content/walkthrough_video.mp4 \
  --out silent.mp4 --expected-frames 1028 --frames-dir /content/walkthrough_job/out/frames

# 8. Mux original audio, scan for black/glitch frames, generate 10-frame QC sheet
walk2blend qc --video silent.mp4 --audio input.mp4 --out final.mp4 --qc-dir qc_out

# 9. Always stop the VM when done
colab stop -s wt-render
```

*(On Windows PowerShell, set env vars with `$env:MODE='full'; ...` before `colab exec`.)*

---

### 2. AI Agent Skill (Antigravity / Claude Code / Codex)
Drop `.agents/skills/walk2blend/` into any workspace — compatible agents auto-discover `SKILL.md` and follow the full verified runbook (including collision checks, preview approval gates, GPU OIDN, REST recovery, and PyAV QC).

---

### 3. Stdio MCP Server (`walk2blend-mcp`)
```bash
pip install -e ".[mcp]"
```
Add [mcp_server/mcp_config.example.json](mcp_server/mcp_config.example.json) to your MCP client config (`~/.gemini/config/mcp_config.json`):

```json
{
  "mcpServers": {
    "walk2blend": {
      "command": "python",
      "args": ["/absolute/path/to/walk2blend/mcp_server/server.py"]
    }
  }
}
```

**10 exposed MCP tools:** `check_environment`, `scan_source_video`, `draft_layout_from_sheets`, `import_colmap_camera`, `validate_layout_path`, `generate_office_textures`, `package_render_bundle`, `check_colab_status`, `fetch_colab_mp4`, `mux_and_qc_video`.

---

## Honest Limitations (and Great PR Ideas!)

Engineering honesty beats hype:
- **`draft` uses Gemini Vision (env var `GEMINI_API_KEY`) or a zero-key prompt pack** — always review the drafted `layout.json` before rendering.
- **Included `.glb` workers are static poses** (no Mixamo/rigged typing or blinking yet).
- **Per-frame OIDN at `20` samples** can show faint shimmer on smooth metallic gradients in motion (e.g., silver laptop lids).
- **Two included presets (`office_v3`, `studio_apartment`)** share the modern minimalist ArchViz builder (`build_scene_v3.py`).

## Roadmap / Good First Issues

- [x] **`walk2blend colmap`** — COLMAP `images.txt` 6-DoF camera trajectory importer (`#1`)
- [x] **`walk2blend draft`** — contact-sheet → collision-repaired `layout.json` generator
- [x] **1-click Google Colab notebook** (`notebooks/walk2blend_demo.ipynb`)
- [ ] **More room presets** — retail store, café, loft, hallway (`#2`)
- [ ] **Temporal denoising pass** — post-render multi-frame denoise (`hqdn3d` / Blender temporal) (`#3`)
- [ ] **Rigged idle character presets** — Mixamo / CC0 animated office workers (`#4`)

See [CONTRIBUTING.md](CONTRIBUTING.md) if you want to claim one!

## Built-in Scene Realism Features (`v3`)
- Auto-fetched CC0 **PolyHaven 2K PBR** maps (`painted_concrete` softened to clean 18% mottling + corner Ambient Occlusion, `oak_veneer_01`)
- Straight neutral `0.60×0.60 m` linear commercial carpet tiles (diffuse + loop-pile bump + roughness) aligned to the ceiling grid
- Perimeter drywall cove soffits with warm indirect LED grazing, slim acoustic T-bar grid, aluminum LED bezels, downlights, chrome sprinklers, red-LED smoke detector
- Sculpted S-curved ergonomic mesh chairs (woven breathable shader, curved spine, dual-wheel hooded casters)
- Hero multi-part pantry (stainless backsplash, under-mount sink + gooseneck faucet, drip coffee maker + hollow glass carafe + coffee liquid, stoneware mugs with handles, multifunction printer)
- Crisp UI dashboard textures on laptops/monitors (properly mapped on vertical `XZ` faces), U-shaped chrome drawer pulls, cable grommets, wall outlets, light switches, silicone glass seams, and subtle `FOG_GLOW` lens halation

## Security
Zero API keys, tokens, or credentials are stored in this repository. Authenticate `google-colab-cli` once directly in your own terminal via `colab sessions`.

## License
[MIT](LICENSE)
