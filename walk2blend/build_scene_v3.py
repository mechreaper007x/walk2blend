"""
Photoreal ArchViz Blender 4.2 scene builder for IMG_5061 Office Walkthrough v3.
Keeps office_layout_v2.json 100% locked (exact dimensions, collisions, desks, workers, camera).
Major upgrades over v2:
  - Optional CC0 PolyHaven 2K PBR wall plaster + oak veneer fetch (clean procedural fallback)
  - AO-darkened mottled cool-grey plaster walls + neutral 0.60x0.60m linear carpet tiles + bump/rough
  - Perimeter cove soffit indirect LED strips + focused spread LEDs + golden sunset SUN streak
  - Sculpted S-curved ergonomic mesh chairs (zero boxy rectangles!) + dark-grey matching headrest
  - Hero multi-part pantry (curved gooseneck faucet, hollow coffee carafe, mugs w/ handles, LCD printer)
  - Crisp laptop/monitor UI screens, U-shaped chrome drawer pulls, grommets, outlets, switches, sprinklers
  - Subtle FOG_GLOW compositor glare for real smartphone-camera LED/window halation
"""
import json
import math
import os
import sys
import urllib.request

import bmesh
import bpy
from mathutils import Matrix, Vector

argv = sys.argv
argv = argv[argv.index("--") + 1 :] if "--" in argv else []

def arg_val(flag, default):
    if flag in argv:
        i = argv.index(flag)
        if i + 1 < len(argv):
            return argv[i + 1]
    return default

LAYOUT_JSON = arg_val("--layout", "office_layout_v2.json")
ASSETS_DIR = arg_val("--assets", "assets")
TEX_DIR = arg_val("--tex", "textures")
PH_DIR = arg_val("--ph_dir", os.path.join(TEX_DIR, "polyhaven"))
OUT_DIR = arg_val("--out", "out_v3")
MODE = arg_val("--mode", "preview")
SAMPLES = int(arg_val("--samples", "48"))
FETCH_PH = arg_val("--fetch_ph", "1") == "1"
SAVE_BLEND = arg_val("--save_blend", os.path.join(OUT_DIR, "office_v3.blend"))
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(PH_DIR, exist_ok=True)

with open(LAYOUT_JSON, "r", encoding="utf-8") as f:
    CFG = json.load(f)

RM_W = CFG["room"]["width_x"]      # 4.80
RM_L = CFG["room"]["length_y"]     # 11.40
RM_H = CFG["room"]["height_z"]     # 2.75

# --- Optional CC0 PolyHaven 2K PBR fetch (graceful fallback if offline) ---
def fetch_polyhaven_pbr(asset_id, target_dir):
    """Returns dict {diff, rough, nor} local paths or empty dict on failure."""
    out = {}
    meta_p = os.path.join(target_dir, f"{asset_id}_meta.json")
    try:
        if not os.path.exists(meta_p):
            req = urllib.request.Request(
                f"https://api.polyhaven.com/files/{asset_id}",
                headers={"User-Agent": "BlenderArchViz/1.0"},
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8"))
            with open(meta_p, "w", encoding="utf-8") as mf:
                json.dump(data, mf)
        else:
            with open(meta_p, "r", encoding="utf-8") as mf:
                data = json.load(mf)
        for key, dst_name in [("Diffuse", "diff"), ("Rough", "rough"), ("nor_gl", "nor")]:
            node = data.get(key, {})
            res_node = node.get("2k") or node.get("1k") or {}
            fmt_node = res_node.get("jpg") or res_node.get("png")
            if not fmt_node or "url" not in fmt_node:
                continue
            ext = ".jpg" if "jpg" in res_node else ".png"
            lp = os.path.join(target_dir, f"{asset_id}_{dst_name}{ext}")
            if not os.path.exists(lp) or os.path.getsize(lp) < 4096:
                req = urllib.request.Request(fmt_node["url"], headers={"User-Agent": "BlenderArchViz/1.0"})
                with urllib.request.urlopen(req, timeout=30) as r, open(lp, "wb") as wf:
                    wf.write(r.read())
            out[dst_name] = lp
        print(f"[PolyHaven] {asset_id}: loaded {list(out.keys())}")
    except Exception as e:
        print(f"[PolyHaven] {asset_id} skipped ({e})")
    return out

PH_WALL = fetch_polyhaven_pbr("painted_concrete", PH_DIR) if FETCH_PH else {}
if not PH_WALL and FETCH_PH:
    PH_WALL = fetch_polyhaven_pbr("plastered_wall_02", PH_DIR)
PH_OAK = fetch_polyhaven_pbr("oak_veneer_01", PH_DIR) if FETCH_PH else {}

# --- Reset Scene ---
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0

def get_col(name):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c

COL_ARCH = get_col("Architecture")
COL_CEIL = get_col("Ceiling")
COL_GLASS = get_col("Glass")
COL_FURN = get_col("Furniture")
COL_PROPS = get_col("Props")
COL_CHARS = get_col("Characters")
COL_LIGHTS = get_col("Lights")

def link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj

def add_box(name, x1, y1, z1, x2, y2, z2, mat, col=COL_ARCH, bevel=0.0, segs=2, smooth=False):
    cx, cy, cz = (x1 + x2) / 2, (y1 + y2) / 2, (z1 + z2) / 2
    sx, sy, sz = abs(x2 - x1), abs(y2 - y1), abs(z2 - z1)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, cy, cz))
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (sx, sy, sz)
    bpy.ops.object.transform_apply(scale=True)
    if bevel > 0:
        m = obj.modifiers.new("Bevel", "BEVEL")
        m.width = bevel
        m.segments = segs
        if smooth:
            bpy.ops.object.shade_smooth()
    if mat:
        obj.data.materials.append(mat)
    return link_obj(obj, col)

def add_cyl(name, loc, radius, height, mat, col=COL_FURN, segs=28, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=segs, radius=radius, depth=height, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    bpy.ops.object.shade_smooth()
    if mat:
        obj.data.materials.append(mat)
    return link_obj(obj, col)

def add_tube_curve(name, pts, radius, mat, col=COL_PROPS, res=10, bev_res=6):
    cdata = bpy.data.curves.new(name + "_Crv", type="CURVE")
    cdata.dimensions = "3D"
    cdata.resolution_u = res
    cdata.bevel_depth = radius
    cdata.bevel_resolution = bev_res
    cdata.use_fill_caps = True
    sp = cdata.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, (x, y, z) in enumerate(pts):
        sp.points[i].co = (x, y, z, 1.0)
    obj = bpy.data.objects.new(name, cdata)
    if mat:
        obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj

def load_img(path, non_color=False):
    im = bpy.data.images.load(path, check_existing=True)
    if non_color:
        im.colorspace_settings.name = "Non-Color"
    return im

# --- Materials (photoreal ArchViz PBR v3) ---
def make_principled(name, color=(0.8, 0.8, 0.8, 1.0), rough=0.5, metal=0.0, spec=0.5, coat=0.0, coat_rough=0.1, emit=None, emit_str=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = spec
    if coat > 0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    if emit is not None:
        bsdf.inputs["Emission Color"].default_value = emit
        bsdf.inputs["Emission Strength"].default_value = emit_str
    return mat

def make_image_screen(name, img_path, emit_str=1.35, fallback_emit=(0.25, 0.34, 0.44, 1.0), axis="XZ"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.04, 0.05, 0.06, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.09
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.45
        bsdf.inputs["Coat Roughness"].default_value = 0.06
    bsdf.inputs["Emission Strength"].default_value = emit_str
    if os.path.exists(img_path):
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        cmb = nt.nodes.new("ShaderNodeCombineXYZ")
        ti = nt.nodes.new("ShaderNodeTexImage")
        ti.image = load_img(img_path)
        nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
        if axis == "XZ":
            nt.links.new(sep.outputs["X"], cmb.inputs["X"])
            nt.links.new(sep.outputs["Z"], cmb.inputs["Y"])
        else:  # YZ (screen facing +X, e.g., printer LCD)
            nt.links.new(sep.outputs["Y"], cmb.inputs["X"])
            nt.links.new(sep.outputs["Z"], cmb.inputs["Y"])
        nt.links.new(cmb.outputs["Vector"], ti.inputs["Vector"])
        nt.links.new(ti.outputs["Color"], bsdf.inputs["Emission Color"])
    else:
        bsdf.inputs["Emission Color"].default_value = fallback_emit
    return mat

def make_wall_plaster():
    """Tactile mottled Venetian cool-grey plaster with subtle corner Ambient Occlusion."""
    mat = bpy.data.materials.new("WallPlasterV3")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.30

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.48, 0.48, 0.48)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    # AO darkening in corners/soffits/baseboards for instant real-photo depth!
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.34
    ao_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ao_ramp.color_ramp.elements[0].position = 0.05
    ao_ramp.color_ramp.elements[0].color = (0.76, 0.76, 0.78, 1.0)
    ao_ramp.color_ramp.elements[1].position = 0.90
    ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao.outputs["AO"], ao_ramp.inputs["Fac"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.inputs["Factor"].default_value = 1.0
    nt.links.new(ao_ramp.outputs["Color"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    if PH_WALL.get("diff"):
        di = nt.nodes.new("ShaderNodeTexImage")
        di.projection = "BOX"
        di.projection_blend = 0.25
        di.image = load_img(PH_WALL["diff"])
        # Blend toward light cool architectural grey (never gloomy dark bunker!)
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 0.14
        hsv.inputs["Value"].default_value = 1.18
        mix_t = nt.nodes.new("ShaderNodeMix")
        mix_t.data_type = "RGBA"
        # Soften concrete scuffs into clean freshly-painted modern office plaster (18% mottling!)
        mix_t.inputs["Factor"].default_value = 0.82
        mix_t.inputs["B"].default_value = (0.76, 0.77, 0.78, 1.0)
        nt.links.new(mp.outputs["Vector"], di.inputs["Vector"])
        nt.links.new(di.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], mix_t.inputs["A"])
        nt.links.new(mix_t.outputs["Result"], mix_ao.inputs["A"])
        if PH_WALL.get("rough"):
            ri = nt.nodes.new("ShaderNodeTexImage")
            ri.projection = "BOX"
            ri.projection_blend = 0.25
            ri.image = load_img(PH_WALL["rough"], non_color=True)
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.72
            mr.inputs["To Max"].default_value = 0.92
            nt.links.new(mp.outputs["Vector"], ri.inputs["Vector"])
            nt.links.new(ri.outputs["Color"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        else:
            bsdf.inputs["Roughness"].default_value = 0.82
        if PH_WALL.get("nor"):
            ni = nt.nodes.new("ShaderNodeTexImage")
            ni.projection = "BOX"
            ni.projection_blend = 0.25
            ni.image = load_img(PH_WALL["nor"], non_color=True)
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = 0.09
            nt.links.new(mp.outputs["Vector"], ni.inputs["Vector"])
            nt.links.new(ni.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        # High-realism procedural mottled Venetian grey plaster (matches wa_f0.jpg!)
        n1 = nt.nodes.new("ShaderNodeTexNoise")
        n1.inputs["Scale"].default_value = 3.2
        n1.inputs["Detail"].default_value = 9.0
        n1.inputs["Roughness"].default_value = 0.62
        n2 = nt.nodes.new("ShaderNodeTexNoise")
        n2.inputs["Scale"].default_value = 38.0
        n2.inputs["Detail"].default_value = 8.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.25
        ramp.color_ramp.elements[0].color = (0.64, 0.65, 0.66, 1.0)
        ramp.color_ramp.elements[1].position = 0.78
        ramp.color_ramp.elements[1].color = (0.80, 0.81, 0.82, 1.0)
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = 0.74
        mr.inputs["To Max"].default_value = 0.91
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.055
        bump.inputs["Distance"].default_value = 0.004
        nt.links.new(mp.outputs["Vector"], n1.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], n2.inputs["Vector"])
        nt.links.new(n1.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], mix_ao.inputs["A"])
        nt.links.new(n1.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        nt.links.new(n2.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_oak_v3():
    """Warm honey-oak veneer catching subtle ceiling LED sheen."""
    mat = bpy.data.materials.new("WarmOakV3")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.14
        bsdf.inputs["Coat Roughness"].default_value = 0.28
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    if PH_OAK.get("diff"):
        mp.inputs["Scale"].default_value = (1.15, 1.15, 1.15)
        di = nt.nodes.new("ShaderNodeTexImage")
        di.projection = "BOX"
        di.projection_blend = 0.15
        di.image = load_img(PH_OAK["diff"])
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 1.08
        hsv.inputs["Value"].default_value = 1.02
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], di.inputs["Vector"])
        nt.links.new(di.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
        if PH_OAK.get("rough"):
            ri = nt.nodes.new("ShaderNodeTexImage")
            ri.projection = "BOX"
            ri.projection_blend = 0.15
            ri.image = load_img(PH_OAK["rough"], non_color=True)
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.30
            mr.inputs["To Max"].default_value = 0.48
            nt.links.new(mp.outputs["Vector"], ri.inputs["Vector"])
            nt.links.new(ri.outputs["Color"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        else:
            bsdf.inputs["Roughness"].default_value = 0.36
        if PH_OAK.get("nor"):
            ni = nt.nodes.new("ShaderNodeTexImage")
            ni.projection = "BOX"
            ni.projection_blend = 0.15
            ni.image = load_img(PH_OAK["nor"], non_color=True)
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = 0.24
            nt.links.new(mp.outputs["Vector"], ni.inputs["Vector"])
            nt.links.new(ni.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        mp.inputs["Scale"].default_value = (13.0, 1.7, 10.0)
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 2.8
        noise.inputs["Detail"].default_value = 8.0
        noise.inputs["Roughness"].default_value = 0.56
        noise.inputs["Distortion"].default_value = 0.60
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.24
        ramp.color_ramp.elements[0].color = (0.33, 0.19, 0.08, 1.0)
        ramp.color_ramp.elements[1].position = 0.78
        ramp.color_ramp.elements[1].color = (0.54, 0.34, 0.16, 1.0)
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = 0.32
        mr.inputs["To Max"].default_value = 0.48
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.04
        bump.inputs["Distance"].default_value = 0.002
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_carpet_v3():
    mat = bpy.data.materials.new("LinearGreyCarpetV3")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.16
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.22
        bsdf.inputs["Sheen Roughness"].default_value = 0.65

    c_p = os.path.join(TEX_DIR, "carpet_linear_grey_v3.png")
    b_p = os.path.join(TEX_DIR, "carpet_bump_v3.png")
    r_p = os.path.join(TEX_DIR, "carpet_rough_v3.png")
    if os.path.exists(c_p):
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        # 2x2 tiles -> 1.20m so each carpet tile aligns cleanly with 0.60x0.60m ceiling grid!
        mp.inputs["Scale"].default_value = (1.0 / 1.20, 1.0 / 1.20, 1.0)
        di = nt.nodes.new("ShaderNodeTexImage")
        di.image = load_img(c_p)
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 1.0
        hsv.inputs["Value"].default_value = 0.56
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], di.inputs["Vector"])
        nt.links.new(di.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
        if os.path.exists(r_p):
            ri = nt.nodes.new("ShaderNodeTexImage")
            ri.image = load_img(r_p, non_color=True)
            nt.links.new(mp.outputs["Vector"], ri.inputs["Vector"])
            nt.links.new(ri.outputs["Color"], bsdf.inputs["Roughness"])
        else:
            bsdf.inputs["Roughness"].default_value = 0.90
        if os.path.exists(b_p):
            bi = nt.nodes.new("ShaderNodeTexImage")
            bi.image = load_img(b_p, non_color=True)
            bump = nt.nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = 0.30
            bump.inputs["Distance"].default_value = 0.004
            nt.links.new(mp.outputs["Vector"], bi.inputs["Vector"])
            nt.links.new(bi.outputs["Color"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.20, 0.21, 0.22, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.92
    return mat

def make_acoustic_tile():
    mat = bpy.data.materials.new("AcousticCeilingTile")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.83, 0.84, 0.85, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.88
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 180.0
    n.inputs["Detail"].default_value = 8.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_chair_mesh():
    mat = bpy.data.materials.new("ChairMeshWoven")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.21, 0.22, 0.24, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.78
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.35
    tc = nt.nodes.new("ShaderNodeTexCoord")
    w1 = nt.nodes.new("ShaderNodeTexWave")
    w1.wave_type = "BANDS"
    w1.bands_direction = "X"
    w1.inputs["Scale"].default_value = 75.0
    w2 = nt.nodes.new("ShaderNodeTexWave")
    w2.wave_type = "BANDS"
    w2.bands_direction = "Z"
    w2.inputs["Scale"].default_value = 75.0
    mx = nt.nodes.new("ShaderNodeMath")
    mx.operation = "MULTIPLY"
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.18
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(tc.outputs["Object"], w1.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], w2.inputs["Vector"])
    nt.links.new(w1.outputs["Fac"], mx.inputs[0])
    nt.links.new(w2.outputs["Fac"], mx.inputs[1])
    nt.links.new(mx.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_glass(name, tint=(0.86, 0.94, 0.93, 1.0), rough=0.018, ior=1.51):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = tint
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["IOR"].default_value = ior
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.96
    else:
        bsdf.inputs["Transmission"].default_value = 0.96
    return mat

MAT_WALL = make_wall_plaster()
MAT_BASEBOARD = make_principled("Baseboard", (0.86, 0.86, 0.85, 1.0), 0.36, spec=0.45, coat=0.10)
MAT_CEIL = make_acoustic_tile()
MAT_GRID = make_principled("CeilingGrid", (0.60, 0.61, 0.62, 1.0), 0.38, 0.45)
MAT_LED = make_principled("CeilingLED", (1.0, 1.0, 1.0, 1.0), 0.08, emit=(0.98, 0.99, 1.0, 1.0), emit_str=16.0)
MAT_COVE_LED = make_principled("CoveLED", (1.0, 0.96, 0.90, 1.0), 0.1, emit=(1.0, 0.93, 0.84, 1.0), emit_str=12.0)
MAT_VENT = make_principled("ACVent", (0.76, 0.77, 0.78, 1.0), 0.34, 0.25)
MAT_CARPET = make_carpet_v3()
MAT_OAK = make_oak_v3()
MAT_BLACK_METAL = make_principled("BlackAnodized", (0.032, 0.034, 0.038, 1.0), 0.28, 0.84, coat=0.08)
MAT_MATTE_PLASTIC = make_principled("MatteBlackPlastic", (0.055, 0.058, 0.064, 1.0), 0.42, 0.05, spec=0.45)
MAT_CHROME = make_principled("Chrome", (0.86, 0.88, 0.90, 1.0), 0.10, 0.98)
MAT_BRUSHED_STEEL = make_principled("BrushedSteel", (0.70, 0.72, 0.74, 1.0), 0.24, 0.92)
MAT_ALUM = make_principled("SilverAlum", (0.74, 0.76, 0.78, 1.0), 0.22, 0.90)
MAT_GLASS = make_glass("ClearTempered", (0.86, 0.94, 0.93, 1.0), 0.018)
MAT_LOBBY_GLASS = make_glass("DarkLobbyGlass", (0.12, 0.17, 0.20, 1.0), 0.03)
MAT_WIN_GLASS = make_glass("ExtWindowGlass", (0.94, 0.97, 0.99, 1.0), 0.015)
MAT_SILICONE = make_principled("SiliconeJoint", (0.74, 0.80, 0.79, 1.0), 0.35, 0.0, spec=0.3)
MAT_CHAIR_MESH = make_chair_mesh()
MAT_CHAIR_SEAT = make_principled("ChairSeatFabric", (0.14, 0.15, 0.17, 1.0), 0.90)
MAT_MONITOR_UI = make_image_screen("MonitorUI", os.path.join(TEX_DIR, "ui_monitor.png"), emit_str=1.35)
MAT_LAPTOP_UI = make_image_screen("LaptopUI", os.path.join(TEX_DIR, "ui_laptop.png"), emit_str=1.55)
MAT_PRINTER_LCD = make_image_screen("PrinterLCD", os.path.join(TEX_DIR, "ui_printer_lcd.png"), emit_str=1.40, axis="YZ")
MAT_PRINTER_BODY = make_principled("PrinterWhiteGrey", (0.72, 0.73, 0.74, 1.0), 0.34, 0.05, coat=0.12)
MAT_PRINTER_DARK = make_principled("PrinterCharcoal", (0.16, 0.17, 0.19, 1.0), 0.38, 0.08)
MAT_COFFEE_LIQ = make_principled("CoffeeLiquid", (0.025, 0.012, 0.006, 1.0), 0.06, 0.0, coat=0.8)
MAT_CERAMIC_W = make_principled("CeramicStoneWhite", (0.90, 0.88, 0.85, 1.0), 0.18, coat=0.55, coat_rough=0.06)
MAT_CERAMIC_G = make_principled("CeramicSlate", (0.26, 0.28, 0.31, 1.0), 0.20, coat=0.55, coat_rough=0.06)
MAT_SOCKET_W = make_principled("SocketWhite", (0.89, 0.89, 0.88, 1.0), 0.28, coat=0.25)
MAT_RED_LED = make_principled("StatusRedLED", (1.0, 0.15, 0.1, 1.0), 0.1, emit=(1.0, 0.12, 0.08, 1.0), emit_str=6.0)
MAT_PAPER = make_principled("PaperSheet", (0.94, 0.94, 0.92, 1.0), 0.86)
MAT_NOTEBOOK = make_principled("NotebookCover", (0.14, 0.18, 0.24, 1.0), 0.72)

# --- 1. Room Shell ---
add_box("Floor", -0.1, -0.1, -0.05, RM_W + 0.1, RM_L + 0.1, 0.0, MAT_CARPET, COL_ARCH)
add_box("Wall_West", -0.15, -0.15, 0.0, 0.0, RM_L + 0.15, RM_H, MAT_WALL, COL_ARCH)
add_box("Wall_East", RM_W, -0.15, 0.0, RM_W + 0.15, RM_L + 0.15, RM_H, MAT_WALL, COL_ARCH)
# Derive North window wall stubs dynamically from CFG["windows_north"] so ANY room layout works!
nw_sorted = sorted(CFG.get("windows_north", []), key=lambda w: w["x1"])
cursor_x = -0.15
for i_w, wn in enumerate(nw_sorted):
    if wn["x1"] > cursor_x + 0.01:
        add_box(f"Wall_N_Stub_{i_w}", cursor_x, RM_L, 0.0, wn["x1"], RM_L + 0.15, RM_H, MAT_WALL, COL_ARCH)
    cursor_x = max(cursor_x, wn["x2"])
if RM_W + 0.15 > cursor_x + 0.01:
    add_box("Wall_N_Stub_End", cursor_x, RM_L, 0.0, RM_W + 0.15, RM_L + 0.15, RM_H, MAT_WALL, COL_ARCH)
for sb in CFG["solid_blocks"]:
    add_box(sb["name"], sb["x1"], sb["y1"], 0.0, sb["x2"], sb["y2"], RM_H, MAT_WALL, COL_ARCH, bevel=0.005)

# Clean crisp 9cm baseboards (dynamic outer walls + solid blocks)
add_box("BB_West", 0.0, 0.0, 0.0, 0.015, RM_L, 0.09, MAT_BASEBOARD, COL_ARCH, bevel=0.002)
add_box("BB_East", RM_W - 0.015, 0.0, 0.0, RM_W, RM_L, 0.09, MAT_BASEBOARD, COL_ARCH, bevel=0.002)
for sb in CFG["solid_blocks"]:
    sn = sb["name"]
    add_box(f"BB_{sn}_E", sb["x2"], sb["y1"], 0.0, sb["x2"] + 0.015, sb["y2"], 0.09, MAT_BASEBOARD, COL_ARCH, bevel=0.002)
    add_box(f"BB_{sn}_W", sb["x1"] - 0.015, sb["y1"], 0.0, sb["x1"], sb["y2"], 0.09, MAT_BASEBOARD, COL_ARCH, bevel=0.002)
    add_box(f"BB_{sn}_S", sb["x1"], sb["y1"] - 0.015, 0.0, sb["x2"], sb["y1"], 0.09, MAT_BASEBOARD, COL_ARCH, bevel=0.002)
    add_box(f"BB_{sn}_N", sb["x1"], sb["y2"], 0.0, sb["x2"], sb["y2"] + 0.015, 0.09, MAT_BASEBOARD, COL_ARCH, bevel=0.002)

# Subtle electrical wall outlets (duplex power + data) & light switches
def add_outlet(name, x, y, z=0.30, wall="W"):
    dx, dy = (0.010, 0.065) if wall in ("W", "E") else (0.065, 0.010)
    ox = x + 0.005 if wall == "W" else (x - 0.005 if wall == "E" else x)
    oy = y + 0.005 if wall == "S" else (y - 0.005 if wall == "N" else y)
    add_box(name, ox - dx, oy - dy, z - 0.042, ox + dx, oy + dy, z + 0.042, MAT_SOCKET_W, COL_ARCH, bevel=0.003)
    for off in (-0.026, 0.026):
        if wall in ("W", "E"):
            add_box(f"{name}_s{off:.2f}", ox + (0.009 if wall == "W" else -0.009) - 0.003, oy + off - 0.013, z - 0.014,
                    ox + (0.009 if wall == "W" else -0.009) + 0.003, oy + off + 0.013, z + 0.014, MAT_PRINTER_DARK, COL_ARCH)
        else:
            add_box(f"{name}_s{off:.2f}", ox + off - 0.013, oy + (0.009 if wall == "S" else -0.009) - 0.003, z - 0.014,
                    ox + off + 0.013, oy + (0.009 if wall == "S" else -0.009) + 0.003, z + 0.014, MAT_PRINTER_DARK, COL_ARCH)

for idx, dk in enumerate(CFG.get("desks", [])):
    my_d = (dk["y1"] + dk["y2"]) / 2
    if dk["facing"] == "W" and dk["x1"] < 0.2:
        add_outlet(f"Outlet_W_{idx}", 0.0, my_d, 0.30, "W")
    elif dk["facing"] == "E" and dk["x2"] > RM_W - 0.2:
        add_outlet(f"Outlet_E_{idx}", RM_W, my_d, 0.30, "E")
if CFG.get("pantry"):
    p_tmp = CFG["pantry"]
    add_outlet("Outlet_P1_Coffee", 0.0, p_tmp["coffee_y"], p_tmp["z_top"] + 0.23, "W")
    add_outlet("Outlet_P1_Print", 0.0, p_tmp["printer_y"], p_tmp["z_top"] + 0.23, "W")

# --- 2. Refined Drop Ceiling + Perimeter Cove Soffit LEDs + Sprinklers ---
add_box("CeilingSlab", -0.15, -0.15, RM_H, RM_W + 0.15, RM_L + 0.15, RM_H + 0.06, MAT_CEIL, COL_CEIL)
# Slimmer refined T-bar acoustic grid (16mm wide)
gx = 0.0
while gx <= RM_W + 0.01:
    add_box(f"GridX_{gx:.1f}", gx - 0.008, 0.0, RM_H - 0.007, gx + 0.008, RM_L, RM_H, MAT_GRID, COL_CEIL)
    gx += 0.60
gy = 0.0
while gy <= RM_L + 0.01:
    add_box(f"GridY_{gy:.1f}", 0.0, gy - 0.008, RM_H - 0.007, RM_W, gy + 0.008, RM_H, MAT_GRID, COL_CEIL)
    gy += 0.60

# Sleek perimeter drywall cove soffits scaled cleanly to room bounds
for side_name, x1, x2, strip_x, aim_x in [
    ("Cove_West_S", 0.0, 0.22, 0.215, 1.0),
    ("Cove_East_M", RM_W - 0.22, RM_W, RM_W - 0.215, -1.0),
]:
    y1, y2 = (0.05, min(5.95, RM_L - 0.6)) if "West" in side_name else (min(3.08, RM_L * 0.30), min(8.32, RM_L - 0.6))
    if y2 <= y1 + 0.5:
        continue
    add_box(side_name, x1, y1, RM_H - 0.14, x2, y2, RM_H, MAT_BASEBOARD, COL_CEIL, bevel=0.003)
    add_box(f"{side_name}_Lip", strip_x - 0.01, y1, RM_H - 0.04, strip_x + 0.01, y2, RM_H - 0.01, MAT_COVE_LED, COL_CEIL)
    cl = bpy.data.lights.new(f"CoveLight_{side_name}", "AREA")
    cl.energy = 68.0
    cl.shape = "RECTANGLE"
    cl.size = 0.08
    cl.size_y = (y2 - y1) * 0.92
    cl.color = (1.0, 0.93, 0.84)
    cl.spread = math.radians(115)
    co = bpy.data.objects.new(f"CoveLight_{side_name}", cl)
    co.location = (strip_x + aim_x * 0.06, (y1 + y2) / 2, RM_H - 0.08)
    co.rotation_euler = (0.0, math.radians(-28 * aim_x), 0.0)
    co.visible_camera = False
    co.visible_glossy = False
    link_obj(co, COL_LIGHTS)

# Recessed 60x60 LED panels clipped cleanly inside room bounds
LED_TILES = [(lx, ly) for (lx, ly) in [
    (1.2, 1.8), (3.6, 1.8),
    (1.2, 4.2), (3.6, 4.2),
    (1.8, 6.6), (3.6, 6.6),
    (1.2, 9.6), (3.0, 9.6), (4.2, 9.6),
] if lx + 0.35 <= RM_W and ly + 0.35 <= RM_L]
for idx, (lx, ly) in enumerate(LED_TILES):
    add_box(f"LED_Bezel_{idx}", lx - 0.292, ly - 0.292, RM_H - 0.011, lx + 0.292, ly + 0.292, RM_H - 0.001, MAT_ALUM, COL_CEIL)
    add_box(f"LED_Panel_{idx}", lx - 0.268, ly - 0.268, RM_H - 0.012, lx + 0.268, ly + 0.268, RM_H - 0.002, MAT_LED, COL_CEIL)
    ld = bpy.data.lights.new(f"AreaLED_{idx}", "AREA")
    ld.energy = 74.0
    ld.shape = "SQUARE"
    ld.size = 0.52
    ld.spread = math.radians(102)
    ld.color = (0.97, 0.985, 1.0)
    lo = bpy.data.objects.new(f"AreaLED_{idx}", ld)
    lo.location = (lx, ly, RM_H - 0.03)
    lo.visible_camera = False
    link_obj(lo, COL_LIGHTS)

# Subtle 4-inch recessed circular downlight cans flanking central corridor
for idx, (dx, dy) in enumerate([(x, y) for (x, y) in [(2.1, 3.0), (2.1, 5.4), (2.1, 7.8), (3.3, 10.5)] if x + 0.15 <= RM_W and y + 0.15 <= RM_L]):
    add_cyl(f"Downlight_Trim_{idx}", (dx, dy, RM_H - 0.006), 0.058, 0.012, MAT_ALUM, COL_CEIL, segs=24)
    add_cyl(f"Downlight_Lens_{idx}", (dx, dy, RM_H - 0.009), 0.044, 0.006, MAT_LED, COL_CEIL, segs=24)

# Chrome fire sprinklers + clean ceiling smoke detector
for idx, (sx, sy) in enumerate([(x, y) for (x, y) in [(1.5, 3.0), (3.3, 3.0), (2.7, 6.6), (3.6, 9.0)] if sx + 0.15 <= RM_W and sy + 0.15 <= RM_L]):
    add_cyl(f"Sprinkler_Ring_{idx}", (sx, sy, RM_H - 0.008), 0.032, 0.010, MAT_CHROME, COL_CEIL, segs=20)
    add_cyl(f"Sprinkler_Head_{idx}", (sx, sy, RM_H - 0.022), 0.012, 0.022, MAT_CHROME, COL_CEIL, segs=16)
add_cyl("SmokeDet_Body", (RM_W * 0.5, RM_L * 0.42, RM_H - 0.020), 0.058, 0.036, MAT_SOCKET_W, COL_CEIL, segs=24)
add_cyl("SmokeDet_LED", (RM_W * 0.5 + 0.035, RM_L * 0.42, RM_H - 0.039), 0.005, 0.004, MAT_RED_LED, COL_CEIL, segs=12)

# Refined 4-way louvered AC vents
VENT_TILES = [(vx, vy) for (vx, vy) in [(1.8, 2.4), (3.0, 5.4), (3.6, 7.8), (3.6, 10.2)] if vx + 0.35 <= RM_W and vy + 0.35 <= RM_L]
for idx, (vx, vy) in enumerate(VENT_TILES):
    add_box(f"ACVent_Outer_{idx}", vx - 0.285, vy - 0.285, RM_H - 0.014, vx + 0.285, vy + 0.285, RM_H - 0.001, MAT_VENT, COL_CEIL, bevel=0.003)
    for k in range(3):
        off = 0.07 + k * 0.068
        for sx, sy, w, d in [
            (vx, vy - off, off * 2, 0.010), (vx, vy + off, off * 2, 0.010),
            (vx - off, vy, 0.010, off * 2), (vx + off, vy, 0.010, off * 2),
        ]:
            add_box(f"ACSlit_{idx}_{k}_{sx:.2f}_{sy:.2f}", sx - w/2, sy - d/2, RM_H - 0.017, sx + w/2, sy + d/2, RM_H - 0.012, MAT_BLACK_METAL, COL_CEIL)

# --- 3. North Windows + South Dark Lobby Glass + Sunset Plaza + Real Sun Streak ---
for wn in CFG["windows_north"]:
    x1, x2 = wn["x1"], wn["x2"]
    add_box(f"{wn['name']}_Sill", x1, RM_L - 0.04, 0.0, x2, RM_L + 0.12, 0.09, MAT_BLACK_METAL, COL_ARCH, bevel=0.003)
    add_box(f"{wn['name']}_Head", x1, RM_L - 0.04, RM_H - 0.08, x2, RM_L + 0.12, RM_H, MAT_BLACK_METAL, COL_ARCH, bevel=0.003)
    add_box(f"{wn['name']}_L", x1, RM_L - 0.03, 0.0, x1 + 0.055, RM_L + 0.10, RM_H, MAT_BLACK_METAL, COL_ARCH, bevel=0.002)
    add_box(f"{wn['name']}_R", x2 - 0.055, RM_L - 0.03, 0.0, x2, RM_L + 0.10, RM_H, MAT_BLACK_METAL, COL_ARCH, bevel=0.002)
    for mx in wn["mullions"]:
        add_box(f"{wn['name']}_Mul_{mx:.1f}", mx - 0.032, RM_L - 0.03, 0.0, mx + 0.032, RM_L + 0.10, RM_H, MAT_BLACK_METAL, COL_ARCH, bevel=0.002)
    add_box(f"{wn['name']}_Pane", x1 + 0.04, RM_L + 0.02, 0.09, x2 - 0.04, RM_L + 0.035, RM_H - 0.08, MAT_WIN_GLASS, COL_GLASS)

add_box("Lobby_Wall_West", -0.15, -0.12, 0.0, 0.60, 0.0, RM_H, MAT_WALL, COL_ARCH)
add_box("Lobby_Threshold", 0.60, -0.05, 0.0, RM_W, 0.06, 0.008, MAT_BRUSHED_STEEL, COL_ARCH, bevel=0.002)
add_box("Lobby_Track_Bot", 0.60, -0.04, 0.008, RM_W, 0.03, 0.058, MAT_BLACK_METAL, COL_GLASS, bevel=0.002)
add_box("Lobby_Track_Top", 0.60, -0.04, RM_H - 0.06, RM_W, 0.03, RM_H, MAT_BLACK_METAL, COL_GLASS, bevel=0.002)
add_box("Lobby_Glass", 0.60, -0.015, 0.058, RM_W, 0.0, RM_H - 0.06, MAT_LOBBY_GLASS, COL_GLASS)
add_box("Lobby_Mullion", 2.30 - 0.025, -0.04, 0.0, 2.30 + 0.025, 0.03, RM_H, MAT_BLACK_METAL, COL_GLASS, bevel=0.002)
add_cyl("Lobby_Handle", (1.42, 0.045, 1.08), 0.015, 0.44, MAT_CHROME, COL_GLASS)
add_box("Lobby_BackFloor", -0.5, -3.6, -0.05, RM_W + 0.5, 0.0, 0.0, make_principled("LobbyFloor", (0.14, 0.15, 0.16, 1.0), 0.28), COL_ARCH)
add_box("Lobby_BackWall", -0.5, -3.6, 0.0, RM_W + 0.5, -3.5, RM_H, make_principled("LobbyBack", (0.08, 0.09, 0.11, 1.0), 0.72), COL_ARCH)

bpy.ops.mesh.primitive_plane_add(size=1.0, location=(RM_W * 0.54, RM_L + 6.1, 1.65), rotation=(math.pi / 2, 0, 0))
ext_plane = bpy.context.active_object
ext_plane.name = "Exterior_Sunset_Plaza"
ext_plane.scale = (20.0, 12.5, 1.0)
bpy.ops.object.transform_apply(scale=True)
ext_mat = bpy.data.materials.new("ExteriorSunsetV3")
ext_mat.use_nodes = True
ent = ext_mat.node_tree
ent.nodes.clear()
out_n = ent.nodes.new("ShaderNodeOutputMaterial")
emit_n = ent.nodes.new("ShaderNodeEmission")
emit_n.inputs["Strength"].default_value = 1.48
ext_img_path = os.path.join(TEX_DIR, "exterior_sunset_clean.jpg")
if os.path.exists(ext_img_path):
    ti = ent.nodes.new("ShaderNodeTexImage")
    ti.image = load_img(ext_img_path)
    ent.links.new(ti.outputs["Color"], emit_n.inputs["Color"])
else:
    emit_n.inputs["Color"].default_value = (0.98, 0.74, 0.52, 1.0)
ent.links.new(emit_n.outputs["Emission"], out_n.inputs["Surface"])
ext_plane.data.materials.append(ext_mat)
link_obj(ext_plane, COL_ARCH)

# Warm sunset window area fill (invisible to camera/glass!)
sun_l = bpy.data.lights.new("Sunset_Window_Fill", "AREA")
sun_l.energy = 520.0
sun_l.shape = "RECTANGLE"
sun_l.size = 4.2
sun_l.size_y = 2.4
sun_l.spread = math.radians(82)
sun_l.color = (1.0, 0.79, 0.57)
sun_o = bpy.data.objects.new("Sunset_Window_Fill", sun_l)
sun_o.location = (2.8, RM_L + 0.55, 1.45)
sun_o.rotation_euler = (-math.radians(82), 0, 0)
sun_o.visible_camera = False
sun_o.visible_glossy = False
sun_o.visible_transmission = False
link_obj(sun_o, COL_LIGHTS)

# Subtle golden-hour SUN lamp grazing inward through North windows onto X1 desk & carpet!
sun_ray = bpy.data.lights.new("GoldenSun", "SUN")
sun_ray.energy = 2.4
sun_ray.angle = math.radians(6.0)
sun_ray.color = (1.0, 0.80, 0.56)
sun_ro = bpy.data.objects.new("GoldenSun", sun_ray)
sun_ro.rotation_euler = (math.radians(-74), 0.0, math.radians(-16))
link_obj(sun_ro, COL_LIGHTS)

# --- 4. Frameless Glass Partitions + Patch Fittings + Silicone Beads ---
def build_glass_panel(name, p1, p2, is_door=False):
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    ang = math.atan2(dy, dx)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(mx, my, RM_H / 2), rotation=(0, 0, ang))
    g = bpy.context.active_object
    g.name = name
    g.scale = (length, 0.012, RM_H - 0.056 if not is_door else RM_H - 0.08)
    bpy.ops.object.transform_apply(scale=True)
    g.data.materials.append(MAT_GLASS)
    link_obj(g, COL_GLASS)
    if not is_door:
        for zc, hh in [(0.02, 0.04), (RM_H - 0.02, 0.04)]:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(mx, my, zc), rotation=(0, 0, ang))
            tr = bpy.context.active_object
            tr.name = f"{name}_Track_{zc:.2f}"
            tr.scale = (length, 0.036, hh)
            bpy.ops.object.transform_apply(scale=True)
            tr.data.materials.append(MAT_BLACK_METAL)
            link_obj(tr, COL_GLASS)
        # Subtle vertical silicone edge bead at panel ends
        for ex, ey in [(x1, y1), (x2, y2)]:
            add_cyl(f"{name}_Sil_{ex:.2f}", (ex, ey, RM_H / 2), 0.005, RM_H - 0.08, MAT_SILICONE, COL_GLASS, segs=8)
    else:
        hx = x1 + math.cos(ang) * 0.08
        hy = y1 + math.sin(ang) * 0.08
        nx, ny = -math.sin(ang), math.cos(ang)
        for pz in [0.06, RM_H - 0.07]:
            pf = add_box(f"{name}_Patch_{pz:.2f}", hx - 0.065, hy - 0.024, pz - 0.036, hx + 0.065, hy + 0.024, pz + 0.036, MAT_BLACK_METAL, COL_GLASS, bevel=0.003)
            pf.rotation_euler = (0, 0, ang)
            # Tiny brushed-steel cap screws
            for bx in (-0.035, 0.035):
                for sgn in (-1, 1):
                    add_cyl(f"{name}_Cap_{pz:.2f}_{bx:.2f}_{sgn}", (hx + math.cos(ang) * bx + nx * 0.026 * sgn, hy + math.sin(ang) * bx + ny * 0.026 * sgn, pz), 0.005, 0.006, MAT_ALUM, COL_GLASS, segs=12, rot=(math.pi / 2, 0, ang))
        lx = x1 + math.cos(ang) * (length - 0.14)
        ly = y1 + math.sin(ang) * (length - 0.14)
        for sgn in [-1, 1]:
            add_cyl(f"{name}_Handle_{sgn}", (lx + nx * 0.052 * sgn, ly + ny * 0.052 * sgn, 1.05), 0.013, 0.44, MAT_BLACK_METAL, COL_GLASS)
        for bz in [0.89, 1.21]:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(lx, ly, bz), rotation=(0, 0, ang))
            br = bpy.context.active_object
            br.scale = (0.022, 0.11, 0.022)
            bpy.ops.object.transform_apply(scale=True)
            br.data.materials.append(MAT_BLACK_METAL)
            link_obj(br, COL_GLASS)

for gp in CFG["glass_partitions"]:
    if gp["type"] == "fixed":
        build_glass_panel(gp["name"], gp["p1"], gp["p2"], is_door=False)
    else:
        hx, hy = gp["hinge"]
        w = gp["width"]
        ang_r = math.radians(gp["angle_deg"])
        build_glass_panel(gp["name"], (hx, hy), (hx + math.cos(ang_r) * w, hy + math.sin(ang_r) * w), is_door=True)

# --- 5. GLB Importer (preserved exact scale/yaw for 4 workers + desk plant) ---
def import_glb_scaled(glb_path, target_height, target_loc, rot_z_deg=0.0, col=COL_CHARS, name_prefix="Asset"):
    if not os.path.exists(glb_path):
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    added = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in added if o.type == "MESH"]
    if not meshes:
        return None
    parent = bpy.data.objects.new(name_prefix, None)
    col.objects.link(parent)
    for o in added:
        if o.parent is None:
            o.parent = parent
    bpy.context.view_layer.update()
    pts = [m.matrix_world @ Vector(c) for m in meshes for c in m.bound_box]
    cur_h = max(0.001, max(p.z for p in pts) - min(p.z for p in pts))
    sc = target_height / cur_h
    parent.scale = (sc, sc, sc)
    parent.rotation_euler = (0, 0, math.radians(rot_z_deg))
    bpy.context.view_layer.update()
    pts2 = [m.matrix_world @ Vector(c) for m in meshes for c in m.bound_box]
    bx_mid = (min(p.x for p in pts2) + max(p.x for p in pts2)) / 2
    by_mid = (min(p.y for p in pts2) + max(p.y for p in pts2)) / 2
    bz_min = min(p.z for p in pts2)
    parent.location = (target_loc[0] - bx_mid, target_loc[1] - by_mid, target_loc[2] - bz_min)
    for o in added:
        link_obj(o, col)
    return parent

# --- 6. Sculpted S-Curved Ergonomic Mesh Chairs + Detailed Electronics ---
def build_ergo_chair(name, cx, cy, face_yaw_deg, is_exec=False):
    grp = bpy.data.objects.new(name, None)
    COL_FURN.objects.link(grp)
    grp.location = (cx, cy, 0.0)
    grp.rotation_euler = (0, 0, -math.radians(face_yaw_deg))
    def par(o):
        o.parent = grp
        return o

    # Gas lift piston + hub
    par(add_cyl(f"{name}_Hub", (0, 0, 0.08), 0.036, 0.06, MAT_BLACK_METAL, COL_FURN))
    par(add_cyl(f"{name}_Stem", (0, 0, 0.25), 0.024, 0.34, MAT_CHROME, COL_FURN))
    par(add_cyl(f"{name}_StemCover", (0, 0, 0.16), 0.031, 0.14, MAT_BLACK_METAL, COL_FURN))
    # Tapered 5-star legs + hooded dual-wheel casters
    for i in range(5):
        a = i * 2 * math.pi / 5
        pts = [
            (math.sin(a) * 0.02, math.cos(a) * 0.02, 0.085),
            (math.sin(a) * 0.16, math.cos(a) * 0.16, 0.078),
            (math.sin(a) * 0.29, math.cos(a) * 0.29, 0.056),
        ]
        par(add_tube_curve(f"{name}_Leg_{i}", pts, 0.017, MAT_BLACK_METAL, COL_FURN, res=4, bev_res=5))
        wx, wy = math.sin(a) * 0.295, math.cos(a) * 0.295
        for side in (-0.012, 0.012):
            px = wx + math.cos(a) * side
            py = wy - math.sin(a) * side
            par(add_cyl(f"{name}_Wheel_{i}_{side:.2f}", (px, py, 0.026), 0.026, 0.010, MAT_MATTE_PLASTIC, COL_FURN, rot=(0, math.pi / 2, -a)))
        par(add_box(f"{name}_Hood_{i}", wx - 0.022, wy - 0.022, 0.036, wx + 0.022, wy + 0.022, 0.058, MAT_BLACK_METAL, COL_FURN, bevel=0.006))

    # Contoured waterfall-front padded seat cushion
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
    for v in bm.verts:
        x = v.co.x * 0.46
        y = v.co.y * 0.45 - 0.015
        z = v.co.z * 0.068
        # Rounded corners & waterfall front dip
        r_xy = math.hypot(v.co.x, v.co.y)
        z -= max(0.0, (r_xy - 0.42)) * 0.035
        if v.co.y > 0.28:
            z -= (v.co.y - 0.28) * 0.055
        v.co = (x, y, z + 0.462)
    me = bpy.data.meshes.new(f"{name}_SeatMesh")
    bm.to_mesh(me)
    bm.free()
    seat_o = bpy.data.objects.new(f"{name}_Seat", me)
    seat_o.data.materials.append(MAT_CHAIR_SEAT)
    for poly in seat_o.data.polygons:
        poly.use_smooth = True
    COL_FURN.objects.link(seat_o)
    par(seat_o)

    # Smooth S-curved ergonomic mesh backrest (wider rounded lumbar, tapered rounded shoulders!)
    top_z = 1.05 if is_exec else 0.96
    bot_z = 0.50
    bm = bmesh.new()
    nx_seg, nz_seg = 10, 12
    verts_grid = []
    for j in range(nz_seg + 1):
        v_t = j / nz_seg
        zz = bot_z + (top_z - bot_z) * v_t
        # Width tapers subtly toward shoulders + rounds top/bottom corners
        half_w = 0.215 - 0.032 * (v_t ** 1.6)
        if v_t > 0.86:
            half_w *= math.sqrt(max(0.25, 1.0 - ((v_t - 0.86) / 0.16) ** 2))
        elif v_t < 0.10:
            half_w *= math.sqrt(max(0.45, 1.0 - ((0.10 - v_t) / 0.13) ** 2))
        # Natural S-curve lumbar push (+Y forward around v_t=0.32, curving back near shoulders)
        lumbar = 0.036 * math.sin(v_t * math.pi * 1.15) - 0.025 * (v_t ** 2)
        row = []
        for i in range(nx_seg + 1):
            u = (i / nx_seg) * 2.0 - 1.0
            xx = u * half_w
            # Gentle cradle wrap around torso (+Y at edges)
            yy = -0.278 + lumbar + 0.024 * (u * u)
            row.append(bm.verts.new((xx, yy, zz)))
        verts_grid.append(row)
    for j in range(nz_seg):
        for i in range(nx_seg):
            bm.faces.new((verts_grid[j][i], verts_grid[j][i+1], verts_grid[j+1][i+1], verts_grid[j+1][i]))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.014)
    me_b = bpy.data.meshes.new(f"{name}_BackMesh")
    bm.to_mesh(me_b)
    bm.free()
    back_o = bpy.data.objects.new(f"{name}_Back", me_b)
    back_o.data.materials.append(MAT_CHAIR_MESH)
    for poly in back_o.data.polygons:
        poly.use_smooth = True
    COL_FURN.objects.link(back_o)
    par(back_o)

    # Curved matte-black spine kept cleanly behind the mesh (zero center poke-through!)
    spine_pts = [(0, -0.02, 0.405), (0, -0.24, 0.415), (0, -0.320, 0.48), (0, -0.312, 0.68), (0, -0.318, 0.86)]
    par(add_tube_curve(f"{name}_Spine", spine_pts, 0.018, MAT_BLACK_METAL, COL_FURN, res=8, bev_res=6))
    # Contoured outer back rim hoop hugging mesh edges seamlessly
    rim_pts = [
        (-0.195, -0.275, bot_z + 0.02), (-0.218, -0.268, bot_z + 0.14),
        (-0.188, -0.278, top_z - 0.10), (-0.115, -0.300, top_z + 0.002),
        (0.115, -0.300, top_z + 0.002), (0.188, -0.278, top_z - 0.10),
        (0.218, -0.268, bot_z + 0.14), (0.195, -0.275, bot_z + 0.02),
    ]
    par(add_tube_curve(f"{name}_BackRim", rim_pts, 0.012, MAT_BLACK_METAL, COL_FURN, res=10, bev_res=5))

    # Matching dark-grey curved headrest for executive chair (NO white rectangle!)
    if is_exec:
        hp_pts = [(0, -0.295, 0.99), (0, -0.295, 1.07), (0, -0.275, 1.13)]
        par(add_tube_curve(f"{name}_HeadStem", hp_pts, 0.015, MAT_BLACK_METAL, COL_FURN, res=6, bev_res=5))
        par(add_box(f"{name}_Headrest", -0.125, -0.300, 1.09, 0.125, -0.250, 1.185, MAT_CHAIR_MESH, COL_FURN, bevel=0.028, segs=3))

    # Curved T-bar armrests connected cleanly underneath seat
    for sgn in (-1, 1):
        arm_pts = [(sgn * 0.16, -0.02, 0.415), (sgn * 0.245, -0.02, 0.44), (sgn * 0.245, -0.02, 0.64)]
        par(add_tube_curve(f"{name}_ArmStem_{sgn}", arm_pts, 0.014, MAT_BLACK_METAL, COL_FURN, res=6, bev_res=5))
        par(add_box(f"{name}_ArmPad_{sgn}", sgn * 0.245 - 0.028, -0.14, 0.64, sgn * 0.245 + 0.028, 0.11, 0.668, MAT_MATTE_PLASTIC, COL_FURN, bevel=0.011, segs=3))

def build_laptop(name, lx, ly, lz, face_yaw_deg):
    grp = bpy.data.objects.new(name, None)
    COL_PROPS.objects.link(grp)
    grp.location = (lx, ly, lz)
    grp.rotation_euler = (0, 0, -math.radians(face_yaw_deg))
    def par(o):
        o.parent = grp
        return o
    par(add_box(f"{name}_Base", -0.16, -0.11, 0.0, 0.16, 0.11, 0.013, MAT_ALUM, COL_PROPS, bevel=0.003))
    par(add_box(f"{name}_KB", -0.132, -0.015, 0.012, 0.132, 0.092, 0.015, MAT_BLACK_METAL, COL_PROPS, bevel=0.001))
    par(add_box(f"{name}_Trackpad", -0.052, -0.092, 0.0125, 0.052, -0.026, 0.0145, MAT_BRUSHED_STEEL, COL_PROPS, bevel=0.001))
    lid = par(add_box(f"{name}_Lid", -0.16, -0.004, 0.0, 0.16, 0.007, 0.21, MAT_ALUM, COL_PROPS, bevel=0.003))
    lid.location = (0, 0.105, 0.013)
    lid.rotation_euler = (-math.radians(18), 0, 0)
    bezel = par(add_box(f"{name}_Bezel", -0.154, -0.006, 0.006, 0.154, -0.003, 0.204, MAT_BLACK_METAL, COL_PROPS))
    bezel.parent = lid
    scr = par(add_box(f"{name}_Scr", -0.146, -0.007, 0.016, 0.146, -0.005, 0.194, MAT_LAPTOP_UI, COL_PROPS))
    scr.parent = lid

def build_monitor_set(name, mx, my, mz, face_yaw_deg):
    grp = bpy.data.objects.new(name, None)
    COL_PROPS.objects.link(grp)
    grp.location = (mx, my, mz)
    grp.rotation_euler = (0, 0, -math.radians(face_yaw_deg))
    def par(o):
        o.parent = grp
        return o
    par(add_box(f"{name}_StandBase", -0.115, 0.04, 0.0, 0.115, 0.20, 0.010, MAT_ALUM, COL_PROPS, bevel=0.003))
    par(add_box(f"{name}_StandNeck", -0.024, 0.115, 0.010, 0.024, 0.14, 0.21, MAT_ALUM, COL_PROPS, bevel=0.002))
    par(add_box(f"{name}_Panel", -0.275, 0.09, 0.125, 0.275, 0.112, 0.445, MAT_BLACK_METAL, COL_PROPS, bevel=0.004))
    par(add_box(f"{name}_Screen", -0.266, 0.088, 0.135, 0.266, 0.091, 0.436, MAT_MONITOR_UI, COL_PROPS))
    par(add_box(f"{name}_KB", -0.185, -0.16, 0.0, 0.185, -0.04, 0.013, MAT_BLACK_METAL, COL_PROPS, bevel=0.003))
    par(add_box(f"{name}_Mouse", 0.22, -0.13, 0.0, 0.278, -0.042, 0.026, MAT_MATTE_PLASTIC, COL_PROPS, bevel=0.012, segs=3))

def add_notebook_pen(name, nx, ny, nz, yaw_deg=12.0):
    nb = add_box(name, -0.085, -0.12, 0.0, 0.085, 0.12, 0.016, MAT_NOTEBOOK, COL_PROPS, bevel=0.003)
    nb.location = (nx, ny, nz)
    nb.rotation_euler = (0, 0, math.radians(yaw_deg))
    pen = add_cyl(f"{name}_Pen", (nx + 0.11, ny, nz + 0.005), 0.0045, 0.14, MAT_CHROME, COL_PROPS, segs=12, rot=(math.pi / 2, 0, math.radians(yaw_deg - 10)))

# Build all 7 desks (exact coordinates from office_layout_v2.json!)
for dk in CFG["desks"]:
    did = dk["id"]
    x1, y1, x2, y2, zt = dk["x1"], dk["y1"], dk["x2"], dk["y2"], dk["z_top"]
    facing = dk["facing"]
    add_box(f"{did}_Top", x1, y1, zt - 0.036, x2, y2, zt, MAT_OAK, COL_FURN, bevel=0.005, segs=3)
    for lx in (x1 + 0.04, x2 - 0.04):
        for ly in (y1 + 0.04, y2 - 0.04):
            add_box(f"{did}_Leg_{lx:.2f}_{ly:.2f}", lx - 0.022, ly - 0.022, 0.0, lx + 0.022, ly + 0.022, zt - 0.036, MAT_BLACK_METAL, COL_FURN, bevel=0.002)
    add_box(f"{did}_Rail1", x1 + 0.04, y1 + 0.04, zt - 0.08, x2 - 0.04, y1 + 0.08, zt - 0.036, MAT_BLACK_METAL, COL_FURN)
    add_box(f"{did}_Rail2", x1 + 0.04, y2 - 0.08, zt - 0.08, x2 - 0.04, y2 - 0.04, zt - 0.036, MAT_BLACK_METAL, COL_FURN)

    mid_x, mid_y = (x1 + x2) / 2, (y1 + y2) / 2
    if facing == "W":
        add_box(f"{did}_Ped", x1 + 0.06, y1 + 0.05, 0.02, x2 - 0.06, y1 + 0.42, zt - 0.04, MAT_OAK, COL_FURN, bevel=0.004)
        for dz in (0.18, 0.38, 0.58):
            add_box(f"{did}_Seam_{dz:.2f}", x2 - 0.061, y1 + 0.06, dz + 0.085, x2 - 0.056, y1 + 0.41, dz + 0.091, MAT_BLACK_METAL, COL_FURN)
            # U-shaped brushed chrome pull
            add_tube_curve(f"{did}_Pull_{dz:.2f}", [(x2 - 0.06, y1 + 0.175, dz), (x2 - 0.040, y1 + 0.175, dz), (x2 - 0.040, y1 + 0.295, dz), (x2 - 0.06, y1 + 0.295, dz)], 0.0045, MAT_CHROME, COL_FURN, res=4, bev_res=4)
        # Black cable grommet inset
        add_cyl(f"{did}_Grommet", (x1 + 0.11, mid_y - 0.30, zt + 0.001), 0.032, 0.005, MAT_MATTE_PLASTIC, COL_PROPS, segs=20)
        chx, chy, cyaw = x2 + 0.34, mid_y + 0.12, -90.0
        dev_x, dev_y = mid_x - 0.06, mid_y + 0.12
    elif facing == "E":
        add_box(f"{did}_Ped", x1 + 0.06, y1 + 0.05, 0.02, x2 - 0.06, y1 + 0.42, zt - 0.04, MAT_OAK, COL_FURN, bevel=0.004)
        for dz in (0.18, 0.38, 0.58):
            add_box(f"{did}_Seam_{dz:.2f}", x1 + 0.056, y1 + 0.06, dz + 0.085, x1 + 0.061, y1 + 0.41, dz + 0.091, MAT_BLACK_METAL, COL_FURN)
            add_tube_curve(f"{did}_Pull_{dz:.2f}", [(x1 + 0.06, y1 + 0.175, dz), (x1 + 0.040, y1 + 0.175, dz), (x1 + 0.040, y1 + 0.295, dz), (x1 + 0.06, y1 + 0.295, dz)], 0.0045, MAT_CHROME, COL_FURN, res=4, bev_res=4)
        add_cyl(f"{did}_Grommet", (x2 - 0.11, mid_y - 0.30, zt + 0.001), 0.032, 0.005, MAT_MATTE_PLASTIC, COL_PROPS, segs=20)
        chx, chy, cyaw = x1 - 0.34, mid_y + 0.12, 90.0
        dev_x, dev_y = mid_x + 0.06, mid_y + 0.12
    else:  # Exec desk X1 facing South
        add_box(f"{did}_Ped", x1 + 0.06, y1 + 0.06, 0.02, x1 + 0.46, y2 - 0.06, zt - 0.04, MAT_OAK, COL_FURN, bevel=0.004)
        add_box(f"{did}_Modesty", x1 + 0.46, y1 + 0.08, 0.30, x2 - 0.06, y1 + 0.11, zt - 0.04, MAT_OAK, COL_FURN, bevel=0.003)
        add_cyl(f"{did}_Grommet", (x1 + 0.24, y1 + 0.18, zt + 0.001), 0.034, 0.005, MAT_MATTE_PLASTIC, COL_PROPS, segs=20)
        chx, chy, cyaw = mid_x + 0.06, y2 + 0.34, 180.0
        dev_x, dev_y = mid_x + 0.04, mid_y + 0.02

    build_ergo_chair(f"{did}_Chair", chx, chy, cyaw, is_exec=(did == "X1"))
    if dk["device"] == "laptop":
        build_laptop(f"{did}_Laptop", dev_x, dev_y, zt, cyaw)
    elif dk["device"] == "monitor":
        build_monitor_set(f"{did}_Monitor", dev_x, dev_y, zt, cyaw)
    elif dk["device"] == "laptop_plant":
        build_laptop(f"{did}_Laptop", dev_x - 0.10, dev_y, zt, cyaw)
        import_glb_scaled(os.path.join(ASSETS_DIR, "prop_desk_plant.glb"), 0.30, (x2 - 0.22, mid_y + 0.06, zt), 0.0, COL_PROPS, "ExecPlant")

    if did == "W1":
        add_notebook_pen("W1_Notebook", mid_x - 0.02, y1 + 0.32, zt, 14.0)
    elif did == "E3":
        add_notebook_pen("E3_Notebook", mid_x + 0.02, y1 + 0.32, zt, -11.0)

    if dk["worker"]:
        wkey = dk["worker"]
        wglb = os.path.join(ASSETS_DIR, f"char_{wkey}.glb")
        if os.path.exists(wglb):
            fwd_rad = math.radians(cyaw)
            wx_off = chx + math.sin(fwd_rad) * 0.12
            wy_off = chy + math.cos(fwd_rad) * 0.12
            import_glb_scaled(wglb, 1.30, (wx_off, wy_off, 0.0), 180.0 - cyaw, COL_CHARS, f"Worker_{wkey}")

# --- 7. Hero Multi-Part Zone 4 Pantry Counter (P1) ---
p1 = CFG.get("pantry")
if not p1:
    print("[Pantry] Skipped (not defined in layout)")
    p1 = {"x1": 0.02, "y1": 0.02, "x2": 0.04, "y2": 0.04, "z_top": -10.0, "sink_y": 0.0, "coffee_y": 0.0, "printer_y": 0.0}
px1, py1, px2, py2, pz = p1["x1"], p1["y1"], p1["x2"], p1["y2"], p1["z_top"]
add_box("P1_Plinth", px1, py1, 0.0, px2 - 0.04, py2, 0.08, MAT_BLACK_METAL, COL_FURN)
add_box("P1_Cabinet", px1, py1, 0.08, px2, py2, pz - 0.032, MAT_OAK, COL_FURN, bevel=0.004)
add_box("P1_Countertop", px1, py1, pz - 0.032, px2 + 0.015, py2, pz, MAT_OAK, COL_FURN, bevel=0.005, segs=3)
# Slim brushed stainless backsplash strip
add_box("P1_Backsplash", px1, py1, pz, px1 + 0.014, py2, pz + 0.16, MAT_BRUSHED_STEEL, COL_ARCH, bevel=0.002)
for k_d in (1, 2, 3):
    dy = py1 + (py2 - py1) * (k_d / 4.0)
    add_box(f"P1_Seam_{dy:.2f}", px2 - 0.002, dy - 0.003, 0.10, px2 + 0.003, dy + 0.003, pz - 0.04, MAT_BLACK_METAL, COL_FURN)
    add_box(f"P1_EdgePull_{dy:.2f}", px2 - 0.004, dy - 0.16, pz - 0.068, px2 + 0.010, dy - 0.04, pz - 0.056, MAT_CHROME, COL_FURN, bevel=0.002)

# Stainless sink + basket drain + smooth curved gooseneck faucet
sy = p1["sink_y"]
add_box("P1_SinkRim", px1 + 0.075, sy - 0.20, pz - 0.004, px2 - 0.065, sy + 0.20, pz + 0.007, MAT_BRUSHED_STEEL, COL_PROPS, bevel=0.004)
add_box("P1_SinkWell", px1 + 0.105, sy - 0.16, pz - 0.001, px2 - 0.095, sy + 0.16, pz + 0.008, make_principled("SinkWellDark", (0.18, 0.20, 0.22, 1.0), 0.22, 0.92), COL_PROPS)
add_cyl("P1_SinkDrain", ((px1 + px2) / 2, sy, pz + 0.009), 0.032, 0.004, MAT_CHROME, COL_PROPS, segs=20)
add_cyl("P1_FaucetFlange", (px1 + 0.055, sy, pz + 0.012), 0.028, 0.024, MAT_CHROME, COL_PROPS, segs=20)
fauc_pts = [
    (px1 + 0.055, sy, pz + 0.02), (px1 + 0.055, sy, pz + 0.21),
    (px1 + 0.068, sy, pz + 0.268), (px1 + 0.115, sy, pz + 0.292),
    (px1 + 0.165, sy, pz + 0.285), (px1 + 0.198, sy, pz + 0.252),
    (px1 + 0.208, sy, pz + 0.212),
]
add_tube_curve("P1_FaucetArc", fauc_pts, 0.010, MAT_CHROME, COL_PROPS, res=14, bev_res=8)
add_cyl("P1_FaucetLever", (px1 + 0.055, sy + 0.042, pz + 0.085), 0.005, 0.075, MAT_CHROME, COL_PROPS, segs=12, rot=(math.pi / 2, 0, 0))

# Multi-part Drip Coffee Maker (base plate + matte housing + steel fascia + hollow carafe + coffee + handle!)
cy_cf = p1["coffee_y"]
add_box("P1_CoffeeBase", px1 + 0.075, cy_cf - 0.115, pz, px2 - 0.135, cy_cf + 0.115, pz + 0.026, MAT_MATTE_PLASTIC, COL_PROPS, bevel=0.006)
add_cyl("P1_CoffeeHotPlate", (px1 + 0.285, cy_cf, pz + 0.028), 0.078, 0.006, MAT_BLACK_METAL, COL_PROPS, segs=24)
add_box("P1_CoffeeTower", px1 + 0.075, cy_cf - 0.105, pz + 0.024, px1 + 0.205, cy_cf + 0.105, pz + 0.34, MAT_MATTE_PLASTIC, COL_PROPS, bevel=0.012, segs=3)
add_box("P1_CoffeeHead", px1 + 0.185, cy_cf - 0.095, pz + 0.235, px1 + 0.355, cy_cf + 0.095, pz + 0.345, MAT_MATTE_PLASTIC, COL_PROPS, bevel=0.012, segs=3)
add_box("P1_CoffeeFascia", px1 + 0.342, cy_cf - 0.075, pz + 0.255, px1 + 0.359, cy_cf + 0.075, pz + 0.325, MAT_BRUSHED_STEEL, COL_PROPS, bevel=0.003)
add_cyl("P1_CoffeeLED", (px1 + 0.360, cy_cf + 0.045, pz + 0.275), 0.004, 0.004, MAT_RED_LED, COL_PROPS, segs=10, rot=(0, math.pi / 2, 0))
# Glass carafe + dark brewed coffee + handle + black lid
add_cyl("P1_CarafeGlass", (px1 + 0.285, cy_cf, pz + 0.105), 0.068, 0.148, MAT_GLASS, COL_PROPS, segs=28)
add_cyl("P1_CarafeCoffee", (px1 + 0.285, cy_cf, pz + 0.066), 0.062, 0.068, MAT_COFFEE_LIQ, COL_PROPS, segs=24)
add_cyl("P1_CarafeLid", (px1 + 0.285, cy_cf, pz + 0.184), 0.070, 0.022, MAT_MATTE_PLASTIC, COL_PROPS, segs=28)
add_tube_curve("P1_CarafeHandle", [
    (px1 + 0.285, cy_cf + 0.065, pz + 0.172), (px1 + 0.285, cy_cf + 0.118, pz + 0.165),
    (px1 + 0.285, cy_cf + 0.122, pz + 0.092), (px1 + 0.285, cy_cf + 0.068, pz + 0.068),
], 0.009, MAT_MATTE_PLASTIC, COL_PROPS, res=8, bev_res=5)

# Two real ceramic mugs with curved C-handles & beveled rims
def add_mug(name, mx, my, mz, mat, yaw_deg=0.0):
    grp = bpy.data.objects.new(name, None)
    COL_PROPS.objects.link(grp)
    grp.location = (mx, my, mz)
    grp.rotation_euler = (0, 0, math.radians(yaw_deg))
    def par(o):
        o.parent = grp
        return o
    bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=0.040, depth=0.094, location=(0, 0, 0.047))
    cup = bpy.context.active_object
    cup.name = f"{name}_Body"
    bm = bmesh.new()
    bm.from_mesh(cup.data)
    top_faces = [f for f in bm.faces if f.normal.z > 0.8]
    if top_faces:
        bmesh.ops.inset_individual(bm, faces=top_faces, thickness=0.006, depth=0.0)
        bmesh.ops.translate(bm, verts=list({v for f in top_faces for v in f.verts}), vec=(0, 0, -0.072))
    bm.to_mesh(cup.data)
    bm.free()
    bpy.ops.object.shade_smooth()
    cup.data.materials.append(mat)
    par(link_obj(cup, COL_PROPS))
    par(add_tube_curve(f"{name}_Handle", [
        (0.036, 0, 0.074), (0.062, 0, 0.072), (0.066, 0, 0.046), (0.060, 0, 0.022), (0.036, 0, 0.022)
    ], 0.0058, mat, COL_PROPS, res=8, bev_res=5))

add_mug("P1_Mug1", px1 + 0.34, cy_cf + 0.22, pz, MAT_CERAMIC_W, 42.0)
add_mug("P1_Mug2", px1 + 0.35, cy_cf + 0.34, pz, MAT_CERAMIC_G, -28.0)

# Detailed Modern Multifunction Office Printer (dual trays, output slot, ADF, glowing LCD!)
py_pr = p1["printer_y"]
add_box("P1_Pr_Base", px1 + 0.055, py_pr - 0.225, pz, px2 - 0.065, py_pr + 0.225, pz + 0.165, MAT_PRINTER_BODY, COL_PROPS, bevel=0.012, segs=3)
add_box("P1_Pr_DrawerSeam", px2 - 0.067, py_pr - 0.20, pz + 0.078, px2 - 0.060, py_pr + 0.20, pz + 0.084, MAT_PRINTER_DARK, COL_PROPS)
add_box("P1_Pr_Grip1", px2 - 0.072, py_pr - 0.05, pz + 0.036, px2 - 0.058, py_pr + 0.05, pz + 0.050, MAT_PRINTER_DARK, COL_PROPS, bevel=0.002)
add_box("P1_Pr_Grip2", px2 - 0.072, py_pr - 0.05, pz + 0.118, px2 - 0.058, py_pr + 0.05, pz + 0.132, MAT_PRINTER_DARK, COL_PROPS, bevel=0.002)
# Recessed dark front output bay + stack of crisp white sheets
add_box("P1_Pr_Recess", px1 + 0.08, py_pr - 0.17, pz + 0.165, px2 - 0.063, py_pr + 0.17, pz + 0.215, MAT_PRINTER_DARK, COL_PROPS, bevel=0.004)
add_box("P1_Pr_Sheets", px2 - 0.18, py_pr - 0.105, pz + 0.168, px2 - 0.025, py_pr + 0.105, pz + 0.182, MAT_PAPER, COL_PROPS, bevel=0.001)
# Upper scanner deck + angled ADF document feeder
add_box("P1_Pr_ScanDeck", px1 + 0.055, py_pr - 0.225, pz + 0.215, px2 - 0.065, py_pr + 0.225, pz + 0.275, MAT_PRINTER_BODY, COL_PROPS, bevel=0.012, segs=3)
add_box("P1_Pr_ADF", px1 + 0.07, py_pr - 0.19, pz + 0.275, px1 + 0.34, py_pr + 0.19, pz + 0.312, MAT_PRINTER_DARK, COL_PROPS, bevel=0.010, segs=3)
add_box("P1_Pr_ADF_Top", px1 + 0.11, py_pr - 0.13, pz + 0.308, px1 + 0.31, py_pr + 0.13, pz + 0.322, MAT_PRINTER_BODY, COL_PROPS, bevel=0.004)
# Slanted front control panel with glowing color LCD touchscreen (centered clearly on front)
cp = add_box("P1_Pr_Panel", px2 - 0.068, py_pr - 0.085, pz + 0.224, px2 - 0.024, py_pr + 0.085, pz + 0.272, MAT_PRINTER_DARK, COL_PROPS, bevel=0.005, smooth=True)
cp.rotation_euler = (0, math.radians(-28), 0)
lcd = add_box("P1_Pr_LCD", -0.002, -0.056, -0.016, 0.002, 0.056, 0.016, MAT_PRINTER_LCD, COL_PROPS)
lcd.parent = cp
lcd.location = (0.023, 0.0, 0.0)

# --- 8. World, Render Engine & Subtle Smartphone Glare Compositor ---
world = bpy.data.worlds.new("OfficeWorldV3")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (0.68, 0.76, 0.88, 1.0)
bg.inputs["Strength"].default_value = 0.10

scene.render.engine = "CYCLES"
scene.cycles.device = "GPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.025
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
scene.cycles.denoising_use_gpu = True
scene.render.use_persistent_data = True
scene.cycles.max_bounces = 8
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 4
scene.cycles.transmission_bounces = 6
scene.cycles.transparent_max_bounces = 6
scene.cycles.sample_clamp_indirect = 6.0

# Subtle realistic FOG_GLOW glare on LED panels & sunset window edges
scene.use_nodes = True
cnt = scene.node_tree
cnt.nodes.clear()
rl = cnt.nodes.new("CompositorNodeRLayers")
gl = cnt.nodes.new("CompositorNodeGlare")
gl.glare_type = "FOG_GLOW"
gl.quality = "MEDIUM"
gl.threshold = 3.2
gl.size = 7
gl.mix = -0.82
co = cnt.nodes.new("CompositorNodeComposite")
cnt.links.new(rl.outputs["Image"], gl.inputs["Image"])
cnt.links.new(gl.outputs["Image"], co.inputs["Image"])

try:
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
    print(f"[Cycles] Device backend: {chosen}")
except Exception as e:
    print(f"[Cycles] Device setup fallback: {e}")

try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    scene.view_settings.view_transform = "Filmic"
scene.view_settings.exposure = -0.45

# --- 9. Camera Rig (exact locked layout keyframes!) ---
cam_cfg = CFG["camera"]
cam_data = bpy.data.cameras.new("WalkCam")
cam_data.lens = cam_cfg["lens_mm"]
cam_data.sensor_width = 36.0
cam_data.sensor_fit = "VERTICAL"
cam_data.clip_start = 0.08
cam_data.clip_end = 100.0
cam_obj = bpy.data.objects.new("WalkCam", cam_data)
scene.collection.objects.link(cam_obj)
scene.camera = cam_obj

def set_cam(obj, x, y, z, yaw_deg, pitch_deg=0.0):
    obj.location = (x, y, z)
    obj.rotation_euler = (math.radians(90.0 + pitch_deg), 0.0, -math.radians(yaw_deg))

fps = cam_cfg["fps"]
kfs = cam_cfg["keyframes"]
unwrapped = [kfs[0][3]]
for i in range(1, len(kfs)):
    d = (kfs[i][3] - unwrapped[-1] + 180.0) % 360.0 - 180.0
    unwrapped.append(unwrapped[-1] + d)

scene.render.fps = fps
scene.frame_start = 1
scene.frame_end = int(round(cam_cfg["duration_s"] * fps))
for i, (t_s, x, y, _, pitch) in enumerate(kfs):
    fi = max(1, min(scene.frame_end, int(round(t_s * fps)) + 1))
    set_cam(cam_obj, x, y, cam_cfg["eye_height_z"], unwrapped[i], pitch)
    cam_obj.keyframe_insert(data_path="location", frame=fi)
    cam_obj.keyframe_insert(data_path="rotation_euler", frame=fi)

if cam_obj.animation_data and cam_obj.animation_data.action:
    for fc in cam_obj.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"

bpy.ops.wm.save_as_mainfile(filepath=SAVE_BLEND)
print(f"[Saved] {SAVE_BLEND}")

# --- 10. Execute Mode ---
if MODE == "preview":
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 94
    if RM_L >= 10.5 and RM_W >= 4.7:
        shots = [
            ("v3_01_entrance.jpg", 1.38, 0.55, 1.40, 8.0, -3.0),
            ("v3_02_cabin.jpg", 2.15, 2.48, 1.40, 114.0, -4.0),
            ("v3_03_hall_north.jpg", 2.25, 4.75, 1.40, 4.0, -3.0),
            ("v3_04_sunset_cabin.jpg", 2.72, 9.05, 1.40, 36.0, -2.0),
            ("v3_05_exec_closeup.jpg", 2.95, 9.25, 1.32, 32.0, -10.0),
            ("v3_06_pantry_hero.jpg", 1.42, 8.55, 1.36, -48.0, -9.0),
            ("v3_07_return_south.jpg", 2.18, 6.80, 1.40, 184.0, -3.0),
        ]
    else:
        # Dynamic preview stills sampled cleanly across any custom layout's camera keyframes
        picks = sorted({round(i * (len(kfs) - 1) / min(5, max(1, len(kfs) - 1))) for i in range(min(6, len(kfs)))})
        shots = [(f"v3_{idx+1:02d}_kf.jpg", kfs[pi][1], kfs[pi][2], cam_cfg["eye_height_z"], kfs[pi][3], kfs[pi][4]) for idx, pi in enumerate(picks)]
    scene.render.resolution_x = 720
    scene.render.resolution_y = 1280
    cam_obj.animation_data_clear()
    for fname, x, y, z, yaw, pitch in shots:
        set_cam(cam_obj, x, y, z, yaw, pitch)
        scene.render.filepath = os.path.join(OUT_DIR, fname)
        bpy.ops.render.render(write_still=True)
        print(f"[PreviewV3] {fname}", flush=True)
