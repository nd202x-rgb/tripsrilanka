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
- Video encoding: ffmpeg (for gameplay review MP4s only; gitignored and never committed)
- NEVER download copyrighted assets, GPL-only libraries, or non-commercial textures/models.
- NEVER commit large evidence files (artifacts/, builds/, *.mp4, *.avi, *.exe, *.pck, *.zip).
"""

COMMON_RULES = f"""
PROJECT ROOT: {PROJECT_DIR}
GODOT BINARY: {GODOT_BIN} (Godot 4.3.stable, GL Compatibility renderer)
{PERMISSIVE_LICENSE_POLICY}
SHARED-VM RULES:
- Work inside `{PROJECT_DIR}` cleanly; preserve all Phase 1 functionality (Colombo-Negombo world, Ashok Leyland Viking private bus, 6 cameras, HUD).
- Do NOT switch git branches or delete unrelated files.
- All GDScript must be valid Godot 4.3 syntax.
- Do NOT use plain boxes/cubes as vehicles. Every 3D vehicle must be sculpted, multi-part, textured PBR `.glb` with real wheels, windshields, lights, mirrors, and interiors.
"""

META = {
    "name": "sri-lanka-sim-phase2",
    "description": "Phase 2: Authentic Sri Lankan Fleet (Red SLTB Bus, Bajaj RE Tuk-Tuk) & Synthesized Sri Lankan Soundscape (Elaborate -> Graphic Design -> Implement -> Critic 10/10 or 6 rounds + Gameplay Video)",
    "product": "Sri Lanka Driving Simulator — Phase 2",
    "soft_time_limit_minutes": 15,
    "phases": [
        {"title": "elaborate", "detail": "Elaborate Phase 2 requirements in detail", "labels": ["p2-elaborator"]},
        {"title": "graphic_design", "detail": "Generate 3D Red SLTB Bus .glb, 3D Bajaj RE Tuk-Tuk .glb & 10 Sri Lankan WAV audio files", "labels": ["p2-graphic-designer"]},
        {"title": "implement", "detail": "Implement SLTB & 3-wheel tuk-tuk physics, AudioManager RPM/SFX, vehicle switching & Phase 2 video", "labels": ["p2-implementer"]},
        {"title": "critic_loop", "detail": "Actor-Critic loop until 10/10 implementation & 10/10 graphics (max 6 rounds)"},
    ],
}

ELABORATE_SCHEMA = {
    "type": "object",
    "properties": {
        "spec_path": {"type": "string"},
        "sltb_requirements": {"type": "array", "items": {"type": "string"}},
        "tuktuk_requirements": {"type": "array", "items": {"type": "string"}},
        "audio_requirements": {"type": "array", "items": {"type": "string"}},
        "acceptance_criteria": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["spec_path", "sltb_requirements", "tuktuk_requirements", "audio_requirements", "acceptance_criteria"],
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


async def elaborate_phase2():
    prompt = f"""{COMMON_RULES}

ROLE: Phase 2 Requirements Elaborator.
Inspect the existing Phase 1 codebase (`scripts/vehicles/`, `scripts/autoload/`, `tools/build_private_bus.py`) and write a detailed specification for **Phase 2: Authentic Sri Lankan Fleet & Soundscape** at `{PROJECT_DIR}/docs/phase2_spec.md`.

Cover in concrete detail:
1. **Red SLTB / CTB Bus (`assets/models/vehicles/sltb_red_bus.glb`)**:
   - Dimensions ~10.0m L x 2.44m W x 3.15m H (forward `-Z`, up `+Y`, tire bottoms `Y=0`).
   - Iconic Sri Lanka Transport Board crimson red body with yellow/white belt stripes, SLTB crest/depot markings (`COLOMBO DEPOT`), plate `WP NA-3104`, destination board (`240 COLOMBO - NEGOMBO | SLTB`), rugged steel front bumper, slatted front grille, round twin headlights + amber indicators, roof vents, extended mirrors, left-side passenger doors, recessed sliding windows, RHD cockpit (steering wheel, analog dashboard gauges, gear lever), classic brown/maroon vinyl passenger seats & steel grab rails, 6 detailed wheels (dual rear, named `Wheel_FL`, `Wheel_FR`, `Wheel_RL`, `Wheel_RR`).
2. **Bajaj RE Three-Wheeler Tuk-Tuk (`assets/models/vehicles/bajaj_re_tuktuk.glb`)**:
   - Dimensions ~2.68m L x 1.32m W x 1.72m H (forward `-Z`, up `+Y`, tire bottoms `Y=0`).
   - Authentic curved front cowl/mudguard over single central front wheel & fork, iconic round central headlight + twin amber indicators, front bumper bar, plate `WP AAE-7291`, curved windshield with wiper, black/charcoal sloped canvas canopy roof on tubular frame with open sides & rear flap window, Sri Lankan red/emerald/yellow taxi livery with `METER TAXI - HIRE` visor sticker, rear engine louvers & taillights, roof rack/decorations.
   - Detailed interior: central driver seat, scooter handlebar with grips, analog speedo + green digital fare meter box on dashboard, interior rearview mirror, wing mirrors, cushioned colorful rear passenger bench.
   - 3 detailed wheels named `Wheel_F`, `Wheel_RL`, `Wheel_RR` (radius ~0.22m, proper 3-wheel geometry).
3. **Authentic Sri Lankan Vehicle & Ambience Soundscape (`assets/audio/*.wav` + `AudioManager` autoload)**:
   - 10 clean 16-bit PCM 44100Hz WAVs synthesized in Python (`numpy`/`scipy`):
     `ashok_leyland_diesel.wav`, `sltb_diesel.wav`, `tuktuk_engine.wav`, `car_engine.wav`, `air_brake.wav`, `bus_air_horn.wav`, `tuktuk_horn.wav`, `door_open.wav`, `bell_ding.wav`, `street_ambience.wav` (+ `rain_loop.wav`).
   - `AudioManager` autoload registered in `project.godot` with RPM/throttle pitch & volume modulation, horn, air brake hiss on heavy brake release, door slide, bell ding, and street ambience.
4. **Vehicle Physics & Live Fleet Switching**:
   - Distinct physics profiles in `VehicleSpecs` + `VehicleController`:
     - SLTB Red Bus: 11,500 kg, 5-speed transmission, classic SLTB torque curve, air brakes.
     - Bajaj RE Tuk-Tuk: 420 kg, genuine **3-wheel `VehicleWheel3D` layout** (1 front steerable wheel, 2 rear drive wheels), nimble tight turning radius, realistic body roll & suspension, 4-speed manual/auto transmission, center cockpit camera view!
   - Quick vehicle switcher key (`V` cycles Ashok Leyland Private Bus -> Red SLTB Bus -> Bajaj RE Tuk-Tuk in-world, or via `GameState.selected_vehicle_id`) while preserving smooth driving & HUD telemetry.
5. **Phase 2 Gameplay Video (`artifacts/phase2_gameplay.mp4`)**:
   - 12-second 1280x720 30fps H.264 `.mp4` (with actual synthesized audio muxed or recorded cleanly!) showcasing:
     - 0–4s: Red SLTB bus driving on Colombo–Negombo A3 highway (chase + RHD cockpit view)
     - 4–9s: Bajaj RE three-wheeler tuk-tuk zipping through Colombo Fort / Pettah with 3-wheel handling (chase + handlebar/meter cockpit view + hero exterior orbit!)
     - 9–12s: Fleet showcase / Ashok Leyland + SLTB + Tuk-Tuk on the Colombo road!
   - Plus crisp keyframe screenshots (`artifacts/phase2_sltb_chase.png`, `artifacts/phase2_sltb_cockpit.png`, `artifacts/phase2_tuktuk_chase.png`, `artifacts/phase2_tuktuk_cockpit.png`, `artifacts/phase2_tuktuk_hero.png`).

Return the structured spec summary.
"""
    return await agent(
        prompt,
        phase="elaborate",
        schema=ELABORATE_SCHEMA,
        label="p2-elaborator",
        vm_mode=SHARED_VM,  # User requested shared VM
        soft_time_limit_minutes=10,
    )


async def graphic_design_phase2(spec, round_index=0, findings=None):
    findings_block = ""
    if findings:
        findings_block = f"\nCRITIC GRAPHICS FINDINGS TO FIX (Round {round_index}):\n{json.dumps(findings, sort_keys=True, indent=2)}\n"

    prompt = f"""{COMMON_RULES}

ROLE: Phase 2 Graphic & Sound Designer (3D Vehicle Artist + Procedural Audio Designer).
Read `{spec['spec_path']}` and inspect `tools/build_private_bus.py` so your art quality matches or exceeds the 10/10 Phase 1 Ashok Leyland bus!{findings_block}

Using ONLY commercially permissive Python libraries (`trimesh`, `pygltflib`, `PIL`, `numpy`, `scipy`), create/refine:
1. **`tools/build_sltb_bus.py`** -> generates `assets/models/vehicles/sltb_red_bus.glb` + textures in `assets/textures/vehicles/sltb_bus/`:
   - Iconic Red SLTB/CTB bus (10.0m L x 2.44m W x 3.15m H, forward `-Z`, up `+Y`, tire bottoms `Y=0`).
   - Deep SLTB crimson red metallic/gloss body with crisp yellow & white horizontal belt stripes, authentic SLTB depot markings, `240 COLOMBO - NEGOMBO` destination board, `WP NA-3104` plate, rugged black steel bumper, chrome slatted front grille, round twin headlights + amber indicators, roof ventilation hatches, side mirrors, recessed sliding windows with clear/tinted glass, left-side passenger doors, detailed RHD cockpit (steering wheel, backlit analog gauges, gear lever), classic vinyl passenger seats & steel grab rails, 6 cylindrical wheels (dual rear, named `Wheel_FL`, `Wheel_FR`, `Wheel_RL`, `Wheel_RR`).
2. **`tools/build_tuktuk.py`** -> generates `assets/models/vehicles/bajaj_re_tuktuk.glb` + textures in `assets/textures/vehicles/tuktuk/`:
   - Unmistakable, super-detailed Sri Lankan **Bajaj RE Three-Wheeler Tuk-Tuk** (2.68m L x 1.32m W x 1.72m H, forward `-Z`, up `+Y`, tire bottoms `Y=0`).
   - Sculpted curved front nose/cowl, central front mudguard over single front wheel & suspension fork, round central headlight + twin amber turn signals, chrome bumper bar, `WP AAE-7291` plate, curved windshield with black frame & wiper, `METER TAXI - HIRE` visor banner, authentic sloped charcoal canvas roof canopy supported by tubular metal frame posts, open side passenger entry, rear canvas flap with small rear window, vibrant Sri Lankan red/emerald/gold lower body livery, rear engine bay louvers, taillights, mudflaps, roof rack.
   - Detailed interior: central driver seat, scooter handlebar with rubber grips & levers, dashboard with analog speedometer & glowing green digital fare meter (`LKR 120.00`), interior rearview mirror, side mirrors, cushioned colorful rear passenger bench.
   - 3 detailed wheels named `Wheel_F` (0, 0.22, -1.02), `Wheel_RL` (-0.56, 0.22, +0.92), `Wheel_RR` (+0.56, 0.22, +0.92).
3. **`tools/build_audio.py`** -> generates all 11 realistic 16-bit PCM 44100Hz WAV audio files in `assets/audio/`:
   - `ashok_leyland_diesel.wav`, `sltb_diesel.wav`, `tuktuk_engine.wav`, `car_engine.wav`, `air_brake.wav`, `bus_air_horn.wav`, `tuktuk_horn.wav`, `door_open.wav`, `bell_ding.wav`, `street_ambience.wav`, `rain_loop.wav`.
   - Ensure looping WAVs have seamless crossfaded loop boundaries (no clicks!) and rich realistic frequency profiles.

Run all 3 Python scripts and verify every `.glb` loads cleanly in `trimesh.load()` with expected bounding boxes & named wheel nodes, and every `.wav` has valid non-zero waveform! Return structured output.
"""
    label = "p2-graphic-designer" if round_index == 0 else f"p2-graphic-designer-r{round_index}"
    phase = "graphic_design" if round_index == 0 else "critic_loop"
    return await agent(
        prompt,
        phase=phase,
        schema=WORK_SCHEMA,
        label=label,
        vm_mode=SHARED_VM,  # User requested shared VM
        soft_time_limit_minutes=15,
    )


async def implement_phase2(spec, graphics_res, round_index=0, findings=None):
    findings_block = ""
    if findings:
        findings_block = f"\nCRITIC IMPLEMENTATION FINDINGS TO FIX (Round {round_index}):\n{json.dumps(findings, sort_keys=True, indent=2)}\n"

    prompt = f"""{COMMON_RULES}

ROLE: Phase 2 Implementer (SLTB & 3-Wheel Tuk-Tuk Physics, AudioManager, Fleet Switching & Phase 2 Gameplay Video).
Read `{spec['spec_path']}` and inspect existing `scripts/vehicles/`, `scripts/autoload/`, `project.godot`, and `scripts/record_phase1.gd`.
Assets generated: {json.dumps(graphics_res['files_created_or_updated'], sort_keys=True)}{findings_block}

IMPLEMENT / REFINE:
1. **`scripts/autoload/audio_manager.gd`** & register `AudioManager="*res://scripts/autoload/audio_manager.gd"` in `project.godot`:
   - Loads all 11 WAVs from `res://assets/audio/`.
   - Provides `set_vehicle_audio(vehicle_id)`, `update_engine(rpm_norm, throttle, speed_kmh)` (smooth pitch/volume curve), `play_horn(vehicle_id)`, `play_air_brake()`, `play_door()`, `play_bell()`, `set_rain_intensity(val)`, and ambient Colombo street hum.
   - Safe in both interactive and headless/xvfb runs (zero errors!).
2. **Update `scripts/vehicles/vehicle_specs.gd` & `scripts/vehicles/vehicle_controller.gd` & `scripts/vehicles/camera_rig.gd`**:
   - Add complete specs & physics for `"sltb_red_bus"` (11,500 kg, 5-speed, air brakes, RHD cockpit camera, headlights/indicators/doors) and `"bajaj_re_tuktuk"` (420 kg, genuine **3-wheel `VehicleWheel3D` setup**: 1 central front steerable wheel + 2 rear drive wheels, nimble tight turning, realistic body roll without tipping over, 4-speed transmission, center cockpit camera cleanly framing the handlebar, fare meter & road ahead!).
   - Wire `AudioManager` calls into `VehicleController` (engine RPM loop, horn on `H`, air brake hiss on bus heavy brake release, door open SFX on `O`).
   - Add quick vehicle switcher (`V` key or `switch_vehicle(vehicle_id)` method in `MainGame`) so the player can seamlessly switch between Ashok Leyland Private Bus, Red SLTB Bus, and Bajaj RE Tuk-Tuk!
   - Update HUD to show current vehicle name cleanly (and hide Air Brake PSI pill when driving the Bajaj Tuk-Tuk, showing Meter/Fare status instead!).
3. **Phase 2 Automated Gameplay Video & Screenshots**:
   - Create `scenes/record_phase2.tscn` + `scripts/record_phase2.gd` that drives:
     - 0–4s: **Red SLTB Bus** accelerating along Colombo–Negombo A3 (3rd-person chase -> RHD cockpit view)
     - 4–9s: **Bajaj RE Three-Wheeler Tuk-Tuk** zipping smoothly along Colombo Fort / Pettah road (3rd-person chase -> handlebar & green meter cockpit view -> close-up hero exterior orbit showing all 3 wheels, canvas canopy & taxi livery!)
     - 9–12s: **Full 3-Vehicle Sri Lankan Fleet Showcase** (Ashok Leyland Viking Private Bus, Red SLTB Bus, and Bajaj RE Tuk-Tuk parked/moving on the Colombo A3 highway with ocean & palms!)
   - Save 5 crisp keyframe PNGs: `artifacts/phase2_sltb_chase.png`, `artifacts/phase2_sltb_cockpit.png`, `artifacts/phase2_tuktuk_chase.png`, `artifacts/phase2_tuktuk_cockpit.png`, `artifacts/phase2_fleet_showcase.png`.
   - Record 12s 1280x720 30fps video (`--write-movie /tmp/phase2_raw.avi --fixed-fps 30 --quit-after 360` under `xvfb-run`), and mux a real showcase audio track (using the generated SLTB diesel + bus horn + tuk-tuk engine + tuk-tuk horn WAVs!) into `artifacts/phase2_gameplay.mp4` (`ffmpeg` H.264 `yuv420p` + AAC audio, `-movflags +faststart`) so when the user plays the video they HEAR the authentic Sri Lankan sounds too!
   - Verify `artifacts/phase2_gameplay.mp4` with `ffprobe` (video + audio streams valid) and verify ZERO Godot script/runtime errors!

Return structured output including `video_path: "{PROJECT_DIR}/artifacts/phase2_gameplay.mp4"`.
"""
    label = "p2-implementer" if round_index == 0 else f"p2-implementer-r{round_index}"
    phase = "implement" if round_index == 0 else "critic_loop"
    return await agent(
        prompt,
        phase=phase,
        schema=WORK_SCHEMA,
        label=label,
        vm_mode=SHARED_VM,  # User requested shared VM
        soft_time_limit_minutes=15,
    )


async def criticize_phase2(spec, round_index):
    prompt = f"""{COMMON_RULES}

ROLE: Phase 2 Strict Critic (Round {round_index + 1} of 6).
Read `{spec['spec_path']}` and rigorously evaluate BOTH **Implementation** and **Graphics** for Phase 2!

INSPECTION STEPS:
1. View ALL 5 rendered screenshots (`artifacts/phase2_*.png`) using the `read` tool!
2. Verify `artifacts/phase2_gameplay.mp4` via `ffprobe` (1280x720, ~12s, H.264 `yuv420p`, valid audio stream) and extract/inspect 1-2 video frames if needed to confirm smooth non-black rendering.
3. Verify all 11 WAV files in `assets/audio/` exist and are valid PCM WAVs, and `AudioManager` is registered in `project.godot` with zero Godot runtime/parse errors.
4. Evaluate **Graphics (1–10)**:
   - Does the Red SLTB bus look unmistakably like an authentic Sri Lankan SLTB bus (crimson red, yellow/white stripe, destination board, proper windows/wheels/cockpit)?
   - Does the Bajaj RE tuk-tuk look genuinely like a Sri Lankan 3-wheeler (curved front cowl, single central front wheel & fork, canvas canopy roof, handlebar & fare meter cockpit, taxi livery — NOT a boxy car)?
   - Are both cockpit views clean & unobstructed? Does the 3-vehicle fleet showcase look cohesive and realistic?
5. Evaluate **Implementation (1–10)**:
   - Does the SLTB bus drive smoothly with heavy 5-speed physics + air brakes?
   - Does the Bajaj RE tuk-tuk drive smoothly with genuine 3-wheel physics (no tipping over, proper steering & body roll)?
   - Is `AudioManager` properly wired for RPM pitch modulation, horns, air brakes, doors, bell, and street ambience?
   - Does Phase 1's Ashok Leyland private bus still work cleanly with zero regressions?
   - Are ONLY commercially permissive tools/libraries used and large artifacts gitignored?

SCORING RULE:
- Set `accepted: true` ONLY when BOTH `implementation_score == 10` AND `graphics_score == 10`!
- If either score < 10, provide concrete, actionable `graphics_findings` and/or `implementation_findings`.
"""
    return await agent(
        prompt,
        phase="critic_loop",
        schema=CRITIC_SCHEMA,
        label=f"p2-critic-r{round_index + 1}",
        vm_mode=SHARED_VM,  # User requested shared VM
        soft_time_limit_minutes=12,
    )


async def main():
    await register_workflow(META)

    log("Phase 2 [1/4]: Elaborating detailed requirements")
    spec = await elaborate_phase2()
    log(f"Requirements elaborated at {spec['spec_path']}")

    log("Phase 2 [2/4]: Running Graphic & Sound Designer (Red SLTB Bus, Bajaj RE Tuk-Tuk, 11 Sri Lankan WAVs)")
    graphics_res = await graphic_design_phase2(spec, round_index=0)
    log(f"Graphic & Sound Designer finished: {graphics_res['status']}")

    log("Phase 2 [3/4]: Running Implementer (SLTB & 3-wheel Tuk-Tuk Physics, AudioManager & Video)")
    impl_res = await implement_phase2(spec, graphics_res, round_index=0)
    log(f"Implementer finished: {impl_res['status']}")

    log("Phase 2 [4/4]: Starting Actor-Critic loop (target: 10/10 impl & 10/10 graphics, max 6 rounds)")
    for r in range(6):
        review = await criticize_phase2(spec, r)
        log(
            f"Critic Round {r + 1}: impl={review['implementation_score']}/10 "
            f"graphics={review['graphics_score']}/10 accepted={review['accepted']}"
        )
        if review["accepted"] and review["implementation_score"] >= 10 and review["graphics_score"] >= 10:
            log(f"Phase 2 ACCEPTED (10/10 impl, 10/10 graphics) on round {r + 1}: {review['summary']}")
            return
        if r == 5:
            log(f"Phase 2 reached 6-round cap (impl={review['implementation_score']}/10, graphics={review['graphics_score']}/10): {review['summary']}")
            return

        if review["graphics_findings"]:
            log(f"Round {r + 1} Graphic Designer fixing {len(review['graphics_findings'])} findings")
            graphics_res = await graphic_design_phase2(spec, round_index=r + 1, findings=review["graphics_findings"])

        combined_impl = list(review["implementation_findings"])
        if review["graphics_findings"] and not combined_impl:
            combined_impl = ["Re-import updated 3D/audio assets and re-record Phase 2 gameplay video & screenshots."]
        if combined_impl:
            log(f"Round {r + 1} Implementer fixing {len(combined_impl)} findings and re-recording video")
            impl_res = await implement_phase2(spec, graphics_res, round_index=r + 1, findings=combined_impl)


asyncio.run(main())
