# Layout JSON Schema & Coordinate System

All coordinates use **metric meters** in Blender Z-up (`+X` = East, `+Y` = North, `+Z` = Up).
Origin `(0, 0, 0)` sits at the South-West floor corner.

## Top-Level Fields
- `room`: `{ "width_x": 4.80, "length_y": 11.40, "height_z": 2.75, "tile_size": 0.60 }`
  Measure `width_x` and `length_y` by counting acoustic ceiling tiles (typically `0.60 × 0.60 m`).
- `solid_blocks`: structural columns and opaque interior partition walls:
  `{ "name": "West_Column", "x1": 0.00, "y1": 6.00, "x2": 1.15, "y2": 8.40 }`
- `windows_north`: exterior glazed openings on `y = length_y`:
  `{ "name": "Z3_Sunset_Window", "x1": 2.30, "x2": 4.70, "mullions": [3.10, 3.90] }`
- `glass_partitions`:
  - Fixed: `{ "name": "Z2_North_Fixed", "p1": [2.30, 3.00], "p2": [4.80, 3.00], "type": "fixed" }`
  - Swing door: `{ "name": "Z3_Door", "hinge": [2.20, 8.40], "width": 0.86, "angle_deg": 82.0, "type": "door" }`
- `desks`:
  `{ "id": "W2", "x1": 0.02, "y1": 3.65, "x2": 0.72, "y2": 5.10, "z_top": 0.75, "facing": "W", "device": "laptop", "worker": "beige_woman" }`
  - `facing`: `"W"` (user sits East looking West), `"E"` (user sits West looking East), or `"S"` (user sits North looking South).
  - `device`: `"laptop"`, `"monitor"`, or `"laptop_plant"`.
  - `worker`: `null` or key matching `assets/char_<worker>.glb`.
- `pantry` (optional): `{ "id": "P1", "x1": 0.02, "y1": 8.45, "x2": 0.55, "y2": 10.45, "z_top": 0.90, "sink_y": 8.78, "coffee_y": 9.35, "printer_y": 9.98 }`
- `camera`:
  - `eye_height_z`: typically `1.40`
  - `res_x`, `res_y`: `720`, `1280` (vertical `9:16`)
  - `fps`: `24`, `duration_s`: match source video
  - `lens_mm`: `16.5` with `sensor_fit = "VERTICAL"` (~26–28 mm smartphone equiv)
  - `keyframes`: `[t_s, x, y, yaw_deg, pitch_deg]` (`yaw_deg = 0` looks North `+Y`, `+90` East `+X`, `180` South `-Y`).

## Validation Rule
Always run `scripts/validate_layout.py` after any edit and fix collisions (`clearance_m >= 0.20`) before launching Colab.
