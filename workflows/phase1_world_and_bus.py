import asyncio
import json

PROJECT_DIR = "/home/ubuntu/repos/sri-lanka-driving-sim"
GODOT_BIN = "/home/ubuntu/.local/bin/godot4"

# User explicitly requested: "implement this game in phases with dynamic workflow and shared VM."
SHARED_VM = "shared"

PERMISSIVE_LICENSE_POLICY = """
COMMERCIALLY PERMISSIVE TOOLS & LIBRARIES ONLY:
- Engine: Godot 4.3 (MIT License)
- 3D/Texture/Audio generation: Python 3 stdlib (PSF), numpy (BSD-3), scipy (BSD-3), Pillow (HPND/MIT-CMU), trimesh (MIT), pygltflib (MIT)
- Video encoding: ffmpeg (standard system tool for recording gameplay review MP4s; videos are gitignored and never shipped/committed)
- NEVER download copyrighted assets, GPL-only libraries, or non-commercial textures/models. Generate original procedural PBR textures and 3D .glb meshes cleanly in Python.
- NEVER commit large evidence files (artifacts/, builds/, *.mp4, *.avi, *.exe, *.pck, *.zip) — .gitignore already excludes them.
"""

COMMON_RULES = f"""
PROJECT ROOT: {PROJECT_DIR}
GODOT BINARY: {GODOT_BIN} (Godot 4.3.stable, GL Compatibility renderer)
{PERMISSIVE_LICENSE_POLICY}
SHARED-VM RULES:
- Work inside `{PROJECT_DIR}` cleanly; do not switch git branches or delete unrelated files.
- All GDScript must be valid Godot 4.3 syntax (no Godot 3 APIs).
- Do NOT use plain boxes/cubes as vehicles or buildings. Every vehicle and landmark must have sculpted multi-part geometry, proper proportions, and PBR textures.
"""

META = {
    "name": "sri-lanka-sim-phase1",
    "description": "Phase 1: Colombo-Negombo A3 Highway World & Ashok Leyland Private Bus (Elaborate -> Graphic Design -> Implement -> Critic 10/10 or 6 rounds + Gameplay Video)",
    "product": "Sri Lanka Driving Simulator — Phase 1",
    "soft_time_limit_minutes": 15,
    "phases": [
        {"title": "elaborate", "detail": "Elaborate Phase 1 requirements in detail", "labels": ["p1-elaborator"]},
        {"title": "graphic_design", "detail": "Design & generate PBR world textures and 3D Ashok Leyland private bus .glb", "labels": ["p1-graphic-designer"]},
        {"title": "implement", "detail": "Implement Colombo-Negombo world, bus physics, 6 cameras, HUD & video capture", "labels": ["p1-implementer"]},
        {"title": "critic_loop", "detail": "Actor-Critic loop until 10/10 implementation & 10/10 graphics (max 6 rounds)"},
    ],
}

ELABORATE_SCHEMA = {
    "type": "object",
    "properties": {
        "spec_path": {"type": "string"},
        "world_requirements": {"type": "array", "items": {"type": "string"}},
        "graphic_requirements": {"type": "array", "items": {"type": "string"}},
        "physics_camera_requirements": {"type": "array", "items": {"type": "string"}},
        "acceptance_criteria": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["spec_path", "world_requirements", "graphic_requirements", "physics_camera_requirements", "acceptance_criteria"],
}

WORK_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string"},
        "files_created_or_updated": {"type": "array", "items": {"type": "string"}},
        "video_path": {"type": "string"},
        "notes": {"type": "string"},
    },
    "required": ["status", "files_created_or_updated", "notes"],
}

CRITIC_SCHEMA = {
    "type": "object",
    "properties": {
        "implementation_score": {"type": "number"},
        "graphics_score": {"type": "number"},
        "accepted": {"type": "boolean"},
        "graphics_findings": {"type": "array", "items": {"type": "string"}},
        "implementation_findings": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": [
        "implementation_score",
        "graphics_score",
        "accepted",
        "graphics_findings",
        "implementation_findings",
        "summary",
    ],
}


async def elaborate_phase1():
    prompt = f"""{COMMON_RULES}

ROLE: Phase 1 Requirements Elaborator.
Write a crisp, concrete engineering & visual specification for **Phase 1: Colombo–Negombo A3 Highway Open-World & Ashok Leyland Viking Private Bus** at `{PROJECT_DIR}/docs/phase1_spec.md`.

Cover in concrete detail:
1. **Colombo–Negombo A3 Highway Corridor (~3.8km playable scenic corridor)**:
   - Landmarks & waypoints: Galle Face Green (Indian Ocean coastline & promenade), Colombo Fort (Clock Tower & colonial facades), Pettah Central Bus Stand (bus bays & vibrant shops), Kelaniya River Bridge (elevated bridge over river), Wattala Town, Ja-Ela Junction & Railway Crossing tracks, Katunayake BIA Airport Junction & E03 Toll Plaza gantry, Negombo Bus Stand & Beach.
   - Left-hand Sri Lankan road markings (white dashed centerlines, yellow road edges, zebra crossings, sidewalks, curbs, street lamps, Sinhala/Tamil/English A3 directional signs, bus stop shelters).
   - Tropical vegetation (sculpted coconut palms with curved trunks & radiating fronds, tropical trees, grass/sand/water PBR materials).
2. **Authentic Sri Lankan Ashok Leyland Viking Private Bus (3D `.glb`)**:
   - Exact proportions (10.4m L x 2.48m W x 3.25m H, forward `-Z`, up `+Y`, tire bottoms `Y=0`).
   - Sculpted chamfered front fascia, raked tinted windshield, brow visor, chrome slatted grille, twin headlight pods + amber indicators, bullbar bumper with Sri Lankan plate (`WP ND-4821`), side mirrors on stalks, left-side passenger doors, recessed side windows, roof rack/spoiler, rear vents & taillights.
   - Vibrant Sri Lankan private bus livery (metallic blue/gold/magenta swooshes) + glowing LED destination board (`187 COLOMBO - NEGOMBO | කොළඹ - මීගමුව`).
   - Detailed Right-Hand Drive interior (driver seat, tilted steering wheel, curved dashboard with gauge faces, 2+2 colorful seat rows, grab poles, neon cyan/magenta ceiling light strips).
   - 6 proper cylindrical wheels with rims/tires (dual rear tires), named `Wheel_FL`, `Wheel_FR`, `Wheel_RL`, `Wheel_RR`.
3. **Core Heavy Bus Physics, 6 Cameras & Driving HUD**:
   - `VehicleBody3D` heavy bus handling (12,000 kg mass, suspension travel/damping, air brake pressure simulation, 6-speed auto/manual transmission + clutch, engine braking, heavy steering, headlights, turn signals, openable doors, keyboard + gamepad input).
   - 6 cameras (`C` cycles, `1-6` direct): First-Person Driver Cockpit (RHD), Close Dash Cockpit, Third-Person Chase, Exterior Orbit, Passenger Cabin, Free Camera.
   - Clean driving HUD (speedometer, RPM, gear, fuel, temp, air brake PSI, camera mode, location banner).
4. **Automated Gameplay Video Recording**:
   - Record a smooth 10-12s 1280x720 30fps H.264 `.mp4` at `artifacts/phase1_gameplay.mp4` driving the Ashok Leyland private bus along the Colombo–Negombo highway (showing 3rd-person chase view, switching to First-Person Cockpit view, and sweeping exterior view) plus keyframe screenshots in `artifacts/phase1_*.png`.

Return the structured specification summary.
"""
    return await agent(
        prompt,
        phase="elaborate",
        schema=ELABORATE_SCHEMA,
        label="p1-elaborator",
        vm_mode=SHARED_VM,  # User requested shared VM
        soft_time_limit_minutes=10,
    )


async def graphic_design_phase1(spec, round_index=0, findings=None):
    findings_block = ""
    if findings:
        findings_block = f"\nCRITIC GRAPHICS FINDINGS TO FIX (Round {round_index}):\n{json.dumps(findings, sort_keys=True, indent=2)}\n"

    prompt = f"""{COMMON_RULES}

ROLE: Phase 1 Graphic Designer (3D Vehicle Artist & PBR Environment Texture Artist).
Read `{spec['spec_path']}` for the full specification.{findings_block}

REQUIREMENTS:
Using ONLY commercially permissive Python libraries (`trimesh`, `pygltflib`, `PIL`, `numpy`), create/refine:
1. **`tools/texture_gen.py`** -> generates high-resolution crisp PBR PNG textures in `assets/textures/world/`:
   - `asphalt_albedo.png` (1024x1024 worn Sri Lankan dark asphalt with crisp left-hand lane markings: white dashed center line, yellow edge lines, subtle tire wear & aggregate grain)
   - `asphalt_roughness.png`, `asphalt_normal.png`
   - `grass_tropical.png`, `sand_beach.png`, `water_ocean.png`, `concrete_sidewalk.png`, `bridge_concrete.png`
   - `shop_facade_1.png`, `shop_facade_2.png`, `shop_facade_3.png`, `colonial_fort.png` (colorful authentic Sri Lankan shopfronts with awnings, shutters, "BAKERY & HOTEL", "SUPER KADE", "PHARMACY", Sinhala/Tamil/English banners)
   - `road_sign_a3.png` (authentic Sri Lankan blue/green highway sign: "A3 COLOMBO - KATUNAYAKE - NEGOMBO")
   - `bus_stop_sign.png` (authentic Sri Lankan blue/yellow bus halt sign)
2. **`tools/build_private_bus.py`** -> generates the hero 3D model `assets/models/vehicles/ashok_leyland_viking.glb` + textures in `assets/textures/vehicles/private_bus/`:
   - 10.4m L x 2.48m W x 3.25m H, forward `-Z`, up `+Y`, tire bottoms `Y=0`.
   - Sculpted multi-part body (NO plain boxes!): chamfered front fascia, raked tinted windshield, brow visor, chrome slatted grille, twin headlights + amber indicators, front bullbar bumper with `WP ND-4821` plate, extended side mirrors, recessed side windows with aluminum frames, left-side front & rear doors, roof luggage rails & spoiler, rear engine vents & taillights.
   - Vibrant metallic blue/gold/magenta Sri Lankan private bus livery texture + glowing emissive LED destination board (`187 COLOMBO - NEGOMBO`).
   - Detailed RHD interior: driver seat, tilted steering wheel on column, curved dashboard with gauge cluster texture, 2+2 colorful patterned passenger seat rows, chrome grab poles, glowing cyan/magenta neon interior light strips.
   - 6 proper cylindrical wheels (dual rear tires) with rubber tires, metallic rims, lug hubs, named `Wheel_FL`, `Wheel_FR`, `Wheel_RL`, `Wheel_RR`.

Run both Python scripts and verify every PNG and `.glb` is generated, non-empty, and loads cleanly in `trimesh.load()`. Return structured output.
"""
    label = "p1-graphic-designer" if round_index == 0 else f"p1-graphic-designer-r{round_index}"
    phase = "graphic_design" if round_index == 0 else "critic_loop"
    return await agent(
        prompt,
        phase=phase,
        schema=WORK_SCHEMA,
        label=label,
        vm_mode=SHARED_VM,  # User requested shared VM
        soft_time_limit_minutes=15,
    )


async def implement_phase1(spec, graphics_res, round_index=0, findings=None):
    findings_block = ""
    if findings:
        findings_block = f"\nCRITIC IMPLEMENTATION FINDINGS TO FIX (Round {round_index}):\n{json.dumps(findings, sort_keys=True, indent=2)}\n"

    prompt = f"""{COMMON_RULES}

ROLE: Phase 1 Implementer (Godot 4.3 World, Physics, Cameras, HUD & Gameplay Video Recorder).
Read `{spec['spec_path']}` for the full specification.
Graphics assets built: {json.dumps(graphics_res['files_created_or_updated'], sort_keys=True)}{findings_block}

IMPLEMENT / REFINE:
1. `project.godot` & `export_presets.cfg`:
   - Godot 4.3, `gl_compatibility`, 1280x720 (stretch `canvas_items`, aspect `expand`), Windows Desktop x86_64 & Linux presets, complete keyboard + gamepad input map (`throttle`, `brake`, `steer_left`, `steer_right`, `handbrake`, `gear_up`, `gear_down`, `toggle_transmission`, `camera_next`, `horn`, `headlights`, `door_toggle`, `indicator_left`, `indicator_right`, `pause`), autoloads `GameState` and `SaveManager`.
2. `scripts/autoload/game_state.gd` & `scripts/autoload/save_manager.gd`:
   - Clean shared state (selected vehicle/mode/route/spawn, LKR money, customizations, graphics preset, transmission mode) + JSON save/load.
3. `scripts/world/colombo_negombo_data.gd`, `scripts/world/world_builder.gd`, `scenes/world/colombo_negombo_world.tscn`:
   - Continuous ~3.8km scenic Colombo–Negombo A3 highway following a smooth Curve3D through Galle Face Green, Colombo Fort, Pettah Central Bus Stand, Kelaniya River Bridge, Wattala, Ja-Ela Railway Crossing, Katunayake E03 Toll Plaza, and Negombo Beach.
   - Apply the PBR textures from `assets/textures/world/` cleanly with proper UV tiling!
   - Solid `StaticBody3D` road & ground collision shapes so the bus drives smoothly without bumping or falling through.
   - Sculpted coconut palms (curved segmented trunks + radiating arched frond blades), Sri Lankan shop buildings with awnings & textured facades, Galle Face & Negombo ocean + sandy beach, Kelaniya bridge with railings & river, street lamps (group `"street_lights"`), bus stop shelters, A3 highway gantry signs, bright tropical ProceduralSkyMaterial + DirectionalLight3D with crisp shadows.
4. `scripts/vehicles/vehicle_specs.gd`, `scripts/vehicles/vehicle_controller.gd`, `scripts/vehicles/camera_rig.gd`, `scenes/vehicles/player_vehicle.tscn`:
   - `VehicleBody3D` heavy bus physics for `ashok_leyland_viking.glb`: 12,000 kg mass, realistic suspension, 6-speed auto/manual transmission, air brake pressure, engine braking, heavy steering, animated wheel spin/steer, working SpotLight3D headlights, turn signals, doors toggle (`O`).
   - 6 camera modes (`C` cycles, `1-6` direct): First-Person RHD Cockpit (clean view over steering wheel & dashboard out the windshield), Close Dash Cockpit, Third-Person Chase, Exterior Orbit, Passenger Cabin, Free Camera.
5. `scenes/main_game.tscn`, `scripts/main_game.gd`, `scripts/ui/phase1_hud.gd`:
   - Clean dark-glass blue-accent HUD displaying Speed (km/h), RPM, Gear, Air Brake PSI, Fuel, Temp, Camera Mode, Current Landmark/Location.
   - Set `run/main_scene="res://scenes/main_game.tscn"` for Phase 1 so launching the game drops right into Colombo–Negombo driving!
6. **Automated Gameplay Video & Screenshot Capture**:
   - Create `scenes/record_phase1.tscn` + `scripts/record_phase1.gd` that drives the Ashok Leyland Viking bus autonomously along the Colombo–Negombo A3 highway (smooth acceleration, steering along the road curve, demonstrating:
     - 0–4s: Third-Person Chase camera driving past Galle Face & Colombo Fort with ocean, palms, buildings, road markings
     - 4–7s: First-Person RHD Cockpit camera showing dashboard, steering wheel, windshield & road ahead
     - 7–10s: Exterior Orbit / Side-Front hero showcase angle showing the full Sri Lankan livery, LED board `187 COLOMBO - NEGOMBO`, spinning wheels, and tropical scenery!)
   - Capture 4 crisp keyframe PNGs in `artifacts/phase1_chase.png`, `artifacts/phase1_cockpit.png`, `artifacts/phase1_hero_bus.png`, `artifacts/phase1_world_overview.png`.
   - Record a smooth 10-second 1280x720 30fps video using Godot's `--write-movie /tmp/phase1_raw.avi --fixed-fps 30 --quit-after 300` under `xvfb-run -a -s "-screen 0 1280x720x24" {GODOT_BIN} --path {PROJECT_DIR} --rendering-driver opengl3 res://scenes/record_phase1.tscn` (or frame-by-frame PNG sequence + `ffmpeg`), then encode to web-compatible H.264 MP4:
     `ffmpeg -y -i /tmp/phase1_raw.avi -c:v libx264 -preset fast -crf 22 -pix_fmt yuv420p -movflags +faststart {PROJECT_DIR}/artifacts/phase1_gameplay.mp4`
   - Verify `artifacts/phase1_gameplay.mp4` exists, is >200KB, has valid H.264 stream (`ffprobe`), and ZERO Godot script/runtime errors occurred!

Return structured output including `video_path: "{PROJECT_DIR}/artifacts/phase1_gameplay.mp4"`.
"""
    label = "p1-implementer" if round_index == 0 else f"p1-implementer-r{round_index}"
    phase = "implement" if round_index == 0 else "critic_loop"
    return await agent(
        prompt,
        phase=phase,
        schema=WORK_SCHEMA,
        label=label,
        vm_mode=SHARED_VM,  # User requested shared VM
        soft_time_limit_minutes=15,
    )


async def criticize_phase1(spec, round_index):
    prompt = f"""{COMMON_RULES}

ROLE: Phase 1 Strict Critic (Round {round_index + 1} of 6).
Read `{spec['spec_path']}` and rigorously evaluate BOTH **Implementation** and **Graphics** for Phase 1!

INSPECTION STEPS:
1. View ALL rendered screenshots in `{PROJECT_DIR}/artifacts/phase1_*.png` using the `read` tool! Also extract 2 frames from `{PROJECT_DIR}/artifacts/phase1_gameplay.mp4` using `ffmpeg` if needed and view them so you verify the actual video isn't black, frozen, or broken!
2. Verify `{PROJECT_DIR}/artifacts/phase1_gameplay.mp4` exists, plays smoothly (check duration ~8-12s, resolution 1280x720, H.264 `yuv420p` via `ffprobe`), and shows real driving movement along the road.
3. Check for ZERO GDScript parse/runtime errors when running Godot.
4. Evaluate **Graphics (1–10)**:
   - Does the Ashok Leyland private bus look genuinely detailed, well-proportioned, recognizable as a Sri Lankan bus (livery, glowing LED board, windows, mirrors, 6 wheels with rims, RHD cockpit & interior — NOT a plain box)?
   - Does the Colombo–Negombo world look rich and distinctly Sri Lankan (PBR asphalt with left-hand lane lines, sidewalks, colorful Sri Lankan shops/buildings, sculpted coconut palms, coastal ocean, sky/lighting/shadows — NOT barren void or stretched textures)?
   - Is the Cockpit view clean, unobstructed (camera not clipping inside seat/roof/pillar!), showing steering wheel, dashboard, and road ahead?
   - Is the HUD sleek, readable, with zero overlapping text?
5. Evaluate **Implementation (1–10)**:
   - Does the bus actually drive smoothly on the road with real `VehicleBody3D` physics (no falling through road, no wild flipping, steering works, gear/speed/RPM/air-brake telemetry updates)?
   - Are all 6 camera modes implemented and working?
   - Are all required Colombo–Negombo landmarks, waypoints, and bus stops built?
   - Are ONLY commercially permissive libraries/tools used and large artifacts gitignored?

SCORING RULE:
- Set `accepted: true` ONLY when BOTH `implementation_score == 10` AND `graphics_score == 10`!
- Be demanding like a AAA art & engineering director, but fair: when everything genuinely looks sharp, cohesive, bug-free, and hits every Phase 1 criterion cleanly, award 10/10!
- If either score < 10, separate concrete, actionable fixes into `graphics_findings` and `implementation_findings`.
"""
    return await agent(
        prompt,
        phase="critic_loop",
        schema=CRITIC_SCHEMA,
        label=f"p1-critic-r{round_index + 1}",
        vm_mode=SHARED_VM,  # User requested shared VM
        soft_time_limit_minutes=12,
    )


async def main():
    await register_workflow(META)

    log("Phase 1 [1/4]: Elaborating detailed requirements")
    spec = await elaborate_phase1()
    log(f"Requirements elaborated at {spec['spec_path']}")

    log("Phase 1 [2/4]: Running Graphic Designer (PBR world textures + 3D Ashok Leyland bus)")
    graphics_res = await graphic_design_phase1(spec, round_index=0)
    log(f"Graphic Designer finished: {graphics_res['status']}")

    log("Phase 1 [3/4]: Running Implementer (World, Physics, 6 Cameras, HUD & Video Recorder)")
    impl_res = await implement_phase1(spec, graphics_res, round_index=0)
    log(f"Implementer finished: {impl_res['status']}")

    log("Phase 1 [4/4]: Starting Actor-Critic loop (target: 10/10 impl & 10/10 graphics, max 6 rounds)")
    for r in range(6):
        review = await criticize_phase1(spec, r)
        log(
            f"Critic Round {r + 1}: impl={review['implementation_score']}/10 "
            f"graphics={review['graphics_score']}/10 accepted={review['accepted']}"
        )
        if review["accepted"] and review["implementation_score"] >= 10 and review["graphics_score"] >= 10:
            log(f"Phase 1 ACCEPTED (10/10 impl, 10/10 graphics) on round {r + 1}: {review['summary']}")
            return
        if r == 5:
            log(f"Phase 1 reached 6-round cap (impl={review['implementation_score']}/10, graphics={review['graphics_score']}/10): {review['summary']}")
            return

        if review["graphics_findings"]:
            log(f"Round {r + 1} Graphic Designer fixing {len(review['graphics_findings'])} findings")
            graphics_res = await graphic_design_phase1(spec, round_index=r + 1, findings=review["graphics_findings"])

        # Always run Implementer after graphics or implementation findings so screenshots & gameplay video are regenerated!
        combined_impl = list(review["implementation_findings"])
        if review["graphics_findings"] and not combined_impl:
            combined_impl = ["Re-import updated 3D/texture assets and re-record Phase 1 gameplay video & screenshots."]
        if combined_impl:
            log(f"Round {r + 1} Implementer fixing {len(combined_impl)} findings and re-recording video")
            impl_res = await implement_phase1(spec, graphics_res, round_index=r + 1, findings=combined_impl)


asyncio.run(main())
