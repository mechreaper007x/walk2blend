"""Package Blender builder, layout JSON, textures, and optional GLB assets into a Colab upload zip."""
import argparse
import json
import os
import zipfile


def package_bundle(
    layout_json: str,
    textures_dir: str,
    assets_dir: str,
    output_zip: str,
    blender_script: str = "",
):
    if not blender_script:
        blender_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build_scene_v3.py")
    if not os.path.exists(blender_script):
        raise FileNotFoundError(f"Missing Blender script: {blender_script}")
    if not os.path.exists(layout_json):
        raise FileNotFoundError(f"Missing layout JSON: {layout_json}")

    os.makedirs(os.path.dirname(os.path.abspath(output_zip)), exist_ok=True)
    added = {}
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.write(blender_script, "build_scene_v3.py")
        added["build_scene_v3.py"] = os.path.getsize(blender_script)
        zf.write(layout_json, "layout.json")
        added["layout.json"] = os.path.getsize(layout_json)
        if textures_dir and os.path.isdir(textures_dir):
            for fn in sorted(os.listdir(textures_dir)):
                fp = os.path.join(textures_dir, fn)
                if os.path.isfile(fp) and fn.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                    arc = f"textures/{fn}"
                    zf.write(fp, arc)
                    added[arc] = os.path.getsize(fp)
        if assets_dir and os.path.isdir(assets_dir):
            for fn in sorted(os.listdir(assets_dir)):
                fp = os.path.join(assets_dir, fn)
                if os.path.isfile(fp) and fn.lower().endswith((".glb", ".gltf")):
                    arc = f"assets/{fn}"
                    zf.write(fp, arc)
                    added[arc] = os.path.getsize(fp)

    return {"zip_path": output_zip, "zip_bytes": os.path.getsize(output_zip), "files": added}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Create a portable zip bundle for Colab Blender rendering")
    ap.add_argument("--layout", required=True)
    ap.add_argument("--textures", default="")
    ap.add_argument("--assets", default="")
    ap.add_argument("--script", default="")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    print(json.dumps(package_bundle(args.layout, args.textures, args.assets, args.out, args.script), indent=2))
