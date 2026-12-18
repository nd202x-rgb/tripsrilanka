# Phase 1 Specification: Colombo–Negombo A3 Highway Open-World & Ashok Leyland Viking Private Bus

**Project:** Sri Lanka Driving Simulator  
**Engine:** Godot 4.3.stable (`GL Compatibility` renderer, 1280×720 base viewport)  
**Target Directory:** `/home/ubuntu/repos/sri-lanka-driving-sim`  
**Licensing Constraint:** Commercially permissive assets & tools only (MIT / BSD-3 / PSF / HPND). All 3D `.glb` meshes and PBR textures must be procedurally generated in Python (`numpy`, `Pillow`, `trimesh`, `pygltflib`, `scipy`). No plain primitive boxes/cubes for vehicles or architectural landmarks.

---

## 1. Colombo–Negombo A3 Highway Open-World Corridor

### 1.1 Corridor Geometry & Road Network
- **Canonical Data Source:** `scripts/world/colombo_negombo_data.gd` (`ColomboNegomboData`).
- **Playable Length:** ~3,800 m continuous scenic coastal & suburban highway along the A3 corridor from Galle Face Green (`Z = 0`) to Negombo (`Z = -3700`), with a 120 m southern lead-in (`Z = +120`) and ~140 m northern runoff (`(-165, 0, -3840)`).
- **Road Cross-Section (`Curve3D` ribbon mesh + static `ConcavePolygonShape3D` / collision mesh):**
  - Asphalt roadway width: `14.0 m` (2 lanes northbound + 2 lanes southbound, `LANE_OFFSET = 3.5 m` from centerline).
  - Left-hand traffic (Sri Lanka standard): Northbound vehicles drive on the `-X` (left) half; southbound vehicles drive on the `+X` (right) half.
  - Raised concrete curbs (`0.18 m` height, `0.30 m` width) and tiled/concrete sidewalks (`2.6 m` wide) flanking both sides in urban/town segments.
  - Road surface PBR material: Procedural weathered tropical asphalt (albedo with subtle aggregate speckle & tire wear tracks, normal map, roughness map `0.68–0.88`).
- **Sri Lankan Left-Hand Road Markings & Street Furniture:**
  - Crisp white dashed lane dividers (`3.0 m` dash / `4.0 m` gap) and solid/double centerlines near bridges and junctions.
  - Solid yellow road-edge lines along both shoulders.
  - White zebra pedestrian crossings at Colombo Fort, Pettah, Wattala, Ja-Ela, Katunayake, and Negombo junctions.
  - Sculpted galvanized steel street lamps with curved swan-neck arms and sodium/LED warm-white luminaire hoods spaced along sidewalks.
  - Trilingual (Sinhala / Tamil / English) A3 Highway overhead gantries and roadside blue/green directional signs (e.g., `A3 කොළඹ - මීගමුව | கொழும்பு - நீர்கொழும்பு | COLOMBO - NEGOMBO`, `BIA AIRPORT ✈`, `E03 EXPRESSWAY`).
  - Sculpted Sri Lankan bus stop shelters (curved corrugated/metal canopy, support pillars, bench, yellow-and-blue bus stop signpost) at the 8 bus stop bays defined in `ColomboNegomboData.get_bus_stops()`.

### 1.2 Eight Iconic Landmarks & Waypoints
Every landmark must use sculpted multi-part geometry (archways, columns, pitched roofs, balustrades, signage, PBR textures) — never plain boxes:

| # | Waypoint ID | Name (Sinhala) | World Position | Visual & Structural Details |
|---|---|---|---|---|
| 1 | `galle_face` | **Galle Face Green** (ගාලු මුවදොර) | `(0, 0, 0)` | Wide oceanfront grass promenade on the west (`-X`) side, stone seawall/balustrade, coastal sandy beach strip, animated/reflective Indian Ocean water plane extending to the horizon, kite/vendor stalls, colonial hotel facade on the east (`+X`) side. |
| 2 | `fort` | **Colombo Fort** (කොළඹ කොටුව) | `(0, 0, -450)` | Sculpted **Colombo Fort Clock Tower** (multi-tiered masonry shaft, arched louvres, 4 illuminated clock faces, crowned turret), heritage white/ochre colonial arcade buildings with colonnades, balconies, and terracotta-tiled pitched roofs. |
| 3 | `pettah` | **Pettah Central Bus Stand** (පිටකොටුව) | `(120, 0, -900)` | Multi-bay covered concrete bus terminal with cantilevered roof ribs and bay signage, colorful multi-story Pettah market shophouses with awnings, shutters, and vibrant shopfront boards; stylized red-and-white striped **Jami Ul-Alfar (Red Mosque)** domes/minarets in the eastern skyline. |
| 4 | `kelaniya` | **Kelaniya River Bridge** (කැලණි පාලම) | `(280, 2.0, -1450)` | Elevated multi-span highway bridge rising to `Y = 2.0 m` with concrete piers, tapered abutments, steel guardrails, expansion joints, and overhead bridge lamp posts spanning the wide muddy-emerald Kelani River water channel with vegetated riverbanks. |
| 5 | `wattala` | **Wattala Town** (වත්තල) | `(240, 1.0, -2000)` | Lively suburban commercial strip along both sides of the A3: two-to-three-story Sri Lankan bakeries, pharmacies, hardware shops, covered verandas, colorful signboards, and tropical roadside greenery. |
| 6 | `ja_ela` | **Ja-Ela Junction & Railway Crossing** (ජා-ඇල) | `(150, 1.0, -2550)` | Busy suburban intersection with town clock/roundabout marker, plus the **Puttalam-line Railway Level Crossing** at `(145, 1.0, -2575)` featuring dual steel rails on timber sleepers embedded across the A3 asphalt, red-and-white striped boom barrier posts, and St. Andrew's cross warning signs with flashing red lights. |
| 7 | `katunayake` | **Katunayake BIA Airport Junction & E03 Toll Plaza** (කටුනායක) | `(40, 2.0, -3100)` | Iconic wide-span curved blue-and-white **E03 Colombo–Katunayake Expressway Toll Plaza** canopy with toll booths, lane status signs (`ETC / CASH`), and **Bandaranaike International Airport (BIA)** directional gantry with stylized aircraft silhouette & terminal control tower visible nearby. |
| 8 | `negombo` | **Negombo Bus Stand & Beach** (මීගමුව) | `(-120, 0, -3700)` | Coastal fishing town terminal with covered bus bays, Negombo Lagoon & golden beach shoreline to the west (`-X`), coastal palm groves, and colorful beachside guesthouses/stalls. |

### 1.3 Tropical Environment, Vegetation & Lighting
- **Sculpted Tropical Vegetation (procedural `.glb` assets):**
  - **Coconut Palms (`coconut_palm.glb`):** Curved, segmented ringed trunks (varying lean angles & heights `9–14 m`), cluster of green/golden coconuts under the crown, and 10–14 arched, serrated radiating palm fronds with double-sided textured/vertex-colored leaf blades.
  - **Tropical Rain Trees / Canopy Trees (`tropical_tree.glb`):** Flared buttress trunks, forked primary branches, and layered multi-cluster foliage canopies (no single spheres/cones).
- **Terrain & PBR Ground Materials:**
  - Procedural tropical grass, coastal golden sand, dark wet shoreline sand, red-laterite Sri Lankan soil shoulders, and ocean/river water shader/material with subtle specular sheen, normal ripples, and coastal depth tinting.
- **Atmosphere & Lighting (`WorldEnvironment` + `DirectionalLight3D`):**
  - Bright tropical coastal Sri Lankan daylight by default (`ProceduralSkyMaterial` with warm golden-white sun disc, azure zenith, humid pale-cyan horizon haze, subtle distance fog for atmospheric depth).
  - Real-time directional shadows enabled on the sun light; GL Compatibility-safe tonemapping (`ACES` or `Filmic`) and ambient sky contribution so both exterior livery and RHD bus interior remain legible and vibrant.

---

## 2. Authentic Sri Lankan Ashok Leyland Viking Private Bus (`assets/models/ashok_leyland_viking.glb`)

### 2.1 Coordinate System & Exact Proportions
- **Dimensions:** `10.40 m` Length (`Z` from `-5.20` front bumper to `+5.20` rear bumper) × `2.48 m` Width (`X` from `-1.24` to `+1.24`) × `3.25 m` Height (`Y` from `0.00` tire contact patch to `3.25` roof rack/AC crown).
- **Orientation:** Forward = `-Z`, Up = `+Y`, Right = `+X` (standard Godot 3D convention).
- **Ground Alignment:** Bottom of all tires sits cleanly at `Y = 0.00 m`; chassis floor deck sits at `Y ≈ 0.92 m` with proper wheel arches clearing the tires.

### 2.2 Sculpted Exterior Geometry & Details
- **Front Fascia:** Chamfered/curved vertical-to-raked fiberglass front nose (`Z ≈ -5.05` to `-5.20`), swept brow sun-visor over the windshield, raked split/panoramic tinted windshield with black rubber gasket trim and dual wiper blades.
- **Grille, Lighting & Bumper:**
  - Recessed horizontal chrome-slatted Ashok Leyland radiator grille with central badge emblem.
  - Twin sculpted rectangular/rounded headlight pods with reflective housings + amber turn-signal lenses flanking them, plus roof-edge amber clearance marker lamps.
  - Heavy steel tubular bullbar / front bumper with chrome accents and authentic Sri Lankan Western Province license plate: **`WP ND-4821`** (yellow rear / white front with black embossed lettering & `WP` prefix).
- **Body Sides & Doors:**
  - Long-stalk exterior side mirrors (left and right, angled for RHD driver visibility).
  - Two left-side (`-X`) passenger entry/exit doors (front & rear-mid) with recessed stairwells and hinged/folding door panels that can animate open/closed via `door_toggle` (`O`).
  - Deeply recessed side passenger windows with dark-tinted glass, sliding window dividers, and brushed aluminum frames.
  - Roofline: Sculpted chrome/painted roof luggage rail, aerodynamic front roof spoiler, roof ventilation hatches, and subtle side rain-drip moldings.
- **Rear Fascia:**
  - Angled rear engine/ventilation louvers, vertical stacked taillight clusters (brake red, turn amber, reverse white), rear emergency/window glass, steel rear bumper, and yellow `WP ND-4821` plate.

### 2.3 Vibrant Sri Lankan Private Bus Livery & LED Destination Board
- **Livery Texture (1024×1024 or 2048×1024 procedural PBR albedo + metallic/roughness):**
  - High-gloss metallic royal blue base (`#1A52B8`, customizable via `GameState`) accented with sweeping dynamic Sri Lankan private bus swooshes in metallic gold (`#F5B82E`), electric magenta (`#E01A7B`), and crisp white pinstripes.
  - Painted route number `187` and subtle decorative side motifs typical of Western Province private express buses.
- **Glowing LED Destination Board:**
  - Mounted behind the upper windshield brow (`Z ≈ -4.85, Y ≈ 2.68`), rendered with an emissive texture displaying **`187 COLOMBO - NEGOMBO | කොළඹ - මීගමුව`** in bright amber/cyan dot-matrix LED styling, clearly legible from exterior views.

### 2.4 Detailed Right-Hand Drive (RHD) Interior
- **Driver Station (`+X` side, `X ≈ +0.78, Z ≈ -4.25`):**
  - Sculpted high-back cushioned driver seat, tilted large-diameter 3-spoke heavy bus steering wheel on an angled steering column (rotates dynamically with steering input), gearshift lever + handbrake stalk.
  - Curved wraparound dashboard with recessed instrument cluster featuring readable gauge dials (speedometer, tachometer, air pressure, temperature, fuel) and backlit toggle switches.
  - Hanging ornamental lotus/tassel or small dashboard shrine accent for authentic Sri Lankan character.
- **Passenger Cabin:**
  - 2+2 colorful upholstered high-back passenger seat rows with armrests lining both sides of a central aisle.
  - Vertical and overhead brushed-steel grab poles and hanging hand straps.
  - Textured ribbed rubber aisle flooring and side-wall paneling.
  - Signature Sri Lankan private bus **emissive neon cyan (`#00D4FF`) and magenta (`#FF2A9D`) ceiling LED light strips** running along the cabin roof coves, casting soft colorful ambiance visible both from inside the cabin and through the windows at dusk/night.

### 2.5 Wheels & Naming Contract
- **6 Cylindrical Wheels (4 `VehicleWheel3D` assemblies):**
  - Front axle (`Z ≈ -3.15, X = ±1.06`): Single heavy truck/bus tires (`radius ≈ 0.50 m`, width `0.29 m`) with deep sculpted treaded sidewalls, lug-nut hubs, and painted steel rims.
  - Rear drive axle (`Z ≈ +2.45, X = ±1.02`): Authentic **dual rear tires** (pair of closely spaced tires on each side of the rear axle, total 4 rear tires + 2 front tires = 6 tires) with deep-dish heavy-duty rims.
  - **Required `.glb` Node Names:** `Wheel_FL`, `Wheel_FR`, `Wheel_RL`, `Wheel_RR` (centered at their respective axle hubs so Godot `VehicleWheel3D` nodes can cleanly parent/bind and spin/steer them).

---

## 3. Core Heavy Bus Physics, 6 Cameras & Driving HUD

### 3.1 Heavy Bus `VehicleBody3D` Physics (`scripts/vehicles/bus_controller.gd`)
- **Mass & Inertia:** `mass = 12000.0 kg` (12-ton heavy passenger bus), lowered center of mass (`center_of_mass_mode = CUSTOM`, `Y ≈ 0.65 m`) to provide authentic body roll without unrealistically flipping on highway curves.
- **Suspension Tuning (per `VehicleWheel3D`):**
  - `wheel_radius = 0.50 m`, `wheel_rest_length = 0.28 m`, `suspension_travel = 0.24 m`.
  - Front stiffness `~48.0`, Rear dual-axle stiffness `~62.0`; damping compression `~3.8`, relaxation `~4.6`; `wheel_friction_slip = 3.2` (rear) / `2.9` (front) for stable heavy grip.
- **Powertrain & 6-Speed Transmission:**
  - Diesel turbo-6 torque curve: Idle `650 RPM`, peak torque `1,350–1,900 RPM`, redline `2,600 RPM`.
  - 6 forward gears (`3.80, 2.35, 1.55, 1.12, 0.86, 0.68`) + Reverse (`-3.60`) + Neutral (`0`), supporting both **Automatic** and **Manual** modes (`toggle_transmission` / `M`, `gear_up` / `E` / `Shift`, `gear_down` / `Q` / `Ctrl`) with simulated clutch engagement lag and smooth shift RPM drop.
  - Realistic top speed ~85–95 km/h on level highway; gradual heavy acceleration (`0–60 km/h` in ~12–16 seconds).
  - **Engine Braking:** Automatic retarder/exhaust drag when off-throttle in lower gears.
- **Air Brake Pressure Simulation:**
  - Dual-circuit air reservoir operating between `0–120 PSI` (nominal `105–120 PSI`).
  - Braking consumes air pressure proportionally (`~4–8 PSI` per hard application); engine-driven compressor recharges pressure at `~5–8 PSI/sec` scaled by RPM.
  - Low-pressure warning triggers below `65 PSI` (HUD indicator turns amber/red); below `40 PSI` spring emergency brakes drag progressively.
- **Steering & Auxiliaries:**
  - Heavy speed-sensitive steering (`max_steer = 0.52 rad` at low speed, tapering to `0.20 rad` at 80 km/h; gradual steering slew rate for bus weight; counter-steer centering).
  - Working **headlights** (`L`: `SpotLight3D` cones + emissive headlight lenses + interior dash glow), **left/right turn signals** (`Z`/`X`: blinking amber meshes + HUD arrows), **brake lights** (bright red rear emission on brake), **openable passenger doors** (`O`: smooth hinge/slide animation on left doors + HUD status), and **horn** (`H`).
  - Full **keyboard + gamepad** support mapped directly to `project.godot` actions.

### 3.2 Six-Camera System (`scripts/vehicles/bus_camera_rig.gd`)
- **Controls:** `C` (`camera_next`) cycles sequentially through all 6 cameras; number keys `1` through `6` select any camera directly.
- **Camera Modes:**
  1. **`1` — First-Person Driver Cockpit (RHD):** Positioned at the RHD driver's eye point (`X ≈ +0.78, Y ≈ 2.22, Z ≈ -4.05`) looking forward through the windshield with steering wheel, dashboard gauges, A-pillars, and side mirrors framed cleanly. Subtle head-bob/acceleration sway.
  2. **`2` — Close Dash Cockpit:** Slightly forward/zoomed RHD perspective (`X ≈ +0.78, Y ≈ 2.15, Z ≈ -4.35`, narrower FOV) maximizing forward road visibility while keeping the top of the wheel and dashboard cluster legible.
  3. **`3` — Third-Person Chase:** Smooth spring-damped follow camera behind and above the bus (`Z ≈ +11.5, Y ≈ 4.3`), dynamically lagging slightly on turns and acceleration to showcase the full bus silhouette and A3 highway ahead.
  4. **`4` — Exterior Orbit:** Mouse-drag / right-stick / automated smooth 360° orbital camera centered on the bus (`radius ≈ 11.5 m`, adjustable pitch/yaw) for inspecting the sculpted bodywork, livery, and landmarks.
  5. **`5` — Passenger Cabin:** Seated inside the bus passenger compartment (`X ≈ -0.45, Y ≈ 2.15, Z ≈ +0.80`) looking forward down the central aisle past the 2+2 colorful seats, grab poles, neon cyan/magenta ceiling lights, and front windshield.
  6. **`6` — Free Camera:** Detached flying camera (`WASD`/arrow or mouse look when active) allowing unrestricted inspection of the A3 corridor, bridges, and bus exterior.

### 3.3 Driving HUD (`scenes/ui/driving_hud.tscn` + `scripts/ui/driving_hud.gd`)
- Clean, modern, semi-transparent dark-glass Sri Lankan highway HUD anchored cleanly to viewport corners (never obstructing the center driving view):
  - **Bottom-Right Instrument Pod:** Digital + arc **Speedometer (`km/h`)**, **RPM** bar/readout, **Gear indicator (`R / N / 1–6` + `AUTO/MAN` badge)**, **Fuel gauge (`%`)**, **Engine Coolant Temp (`°C`)**, and **Air Brake Pressure (`PSI`)** with low-pressure warning state (`< 65 PSI`).
  - **Bottom-Left Status Strip:** Indicator icons for Headlights (`L`), Left/Right Turn Signals (`Z`/`X`), Passenger Doors (`O` — Open/Closed), Handbrake (`SPACE`), and active **Camera Mode** name (`[1] Driver Cockpit`, `[3] Chase Cam`, etc.).
  - **Top-Center Location Banner:** Displays current Sri Lankan highway zone in English & Sinhala (e.g., `Galle Face Green — ගාලු මුවදොර`) that updates smoothly as the bus drives north through the 8 A3 waypoints, plus distance progress along the A3 corridor.

---

## 4. Automated Gameplay Video Recording & Visual Evidence

- **Scripted Capture Runner (`scripts/tools/record_phase1_gameplay.gd` or dedicated capture scene/mode):**
  - Launches the Phase 1 Colombo–Negombo world headless/virtual-display (`xvfb-run` + Godot 4.3 GL Compatibility) at `1280×720`, `30 FPS` fixed timestep capture (`--write-movie` or frame-by-frame viewport PNG dump piped to `ffmpeg`).
  - **Choreographed 10–12 Second Drive Sequence (300–360 frames @ 30 FPS):**
    - `0.0s – 4.5s`: **Third-Person Chase View (`Cam 3`)** — Bus pulls away smoothly from Galle Face Green along the left-hand A3 highway past palm trees, Indian Ocean coastline, road markings, and towards Colombo Fort Clock Tower; headlights & turn signal briefly demonstrated.
    - `4.5s – 8.0s`: **First-Person RHD Driver Cockpit (`Cam 1`)** — Seamless switch inside the detailed RHD cockpit showing rotating steering wheel, glowing gauges, windshield view of Colombo Fort / colonial facades, and live HUD telemetry (speed rising, gear shifting, RPM & air PSI active).
    - `8.0s – 11.5s`: **Sweeping Exterior Orbit View (`Cam 4`)** — Smooth orbital sweep around the moving Ashok Leyland Viking private bus showcasing the metallic blue/gold/magenta livery, glowing `187 COLOMBO - NEGOMBO | කොළඹ - මීගමුව` LED board, dual rear wheels, roof spoiler, and tropical highway backdrop.
- **Required Output Artifacts (gitignored under `artifacts/`):**
  - `artifacts/phase1_gameplay.mp4`: Smooth 10–12s, `1280×720`, `30 fps`, H.264 (`yuv420p`) MP4 video.
  - Keyframe PNG screenshots in `artifacts/phase1_*.png` (e.g., `phase1_chase.png`, `phase1_cockpit.png`, `phase1_exterior_orbit.png`, `phase1_cabin.png`, `phase1_landmarks.png`) verifying visual quality across views.

---

## 5. Planned File Layout (Phase 1)

| Path | Responsibility |
|---|---|
| `tools/generate_phase1_assets.py` | Procedural Python generator (`trimesh`, `pygltflib`, `Pillow`, `numpy`) producing `ashok_leyland_viking.glb`, `coconut_palm.glb`, `tropical_tree.glb`, landmark `.glb`s, and PBR road/terrain/livery textures. |
| `assets/models/ashok_leyland_viking.glb` | Sculpted Ashok Leyland Viking private bus with RHD interior, livery, LED board, and 6 wheels (`Wheel_FL/FR/RL/RR`). |
| `assets/models/coconut_palm.glb`, `tropical_tree.glb` | Sculpted tropical vegetation meshes. |
| `assets/textures/*.png` | Procedural PBR textures (asphalt, sand, grass, bus livery, LED board, Sinhala/Tamil/English road signs, gauge faces). |
| `scripts/world/colombo_negombo_world.gd` & `scenes/world/colombo_negombo_world.tscn` | Builds the 3.8 km A3 highway ribbon, road markings, sidewalks, 8 landmarks, ocean/river water, tropical vegetation, and lighting. |
| `scripts/vehicles/bus_controller.gd` & `scenes/vehicles/ashok_leyland_bus.tscn` | `VehicleBody3D` heavy bus physics, 6-speed auto/manual transmission, air brake PSI, lighting, doors, steering wheel animation. |
| `scripts/vehicles/bus_camera_rig.gd` | 6-camera rig (`C` cycle, `1–6` direct) with smooth damping and orbit/free-cam controls. |
| `scripts/ui/driving_hud.gd` & `scenes/ui/driving_hud.tscn` | Speedometer, RPM, gear, fuel, temp, air brake PSI, camera mode, and bilingual location banner. |
| `scripts/tools/record_phase1_gameplay.gd` | Automated 10–12s gameplay capture driver producing `artifacts/phase1_gameplay.mp4` and `artifacts/phase1_*.png`. |

---

## 6. Acceptance Criteria

1. **Zero Godot Errors:** Project opens and runs cleanly in Godot 4.3 (`GL Compatibility`) with zero GDScript parse errors, missing resource errors, or physics/collision runtime errors.
2. **Complete 3.8 km A3 Corridor:** Continuous drivable 14 m road with collision from Galle Face Green (`Z = 0`) to Negombo (`Z = -3700`), featuring all 8 distinct multi-part landmarks, left-hand road markings, trilingual A3 signs, bus stop shelters, sculpted coconut palms/tropical trees, and Indian Ocean / Kelani River water.
3. **Authentic Ashok Leyland Viking `.glb`:** Verified exact dimensions (`10.4m × 2.48m × 3.25m`, `-Z` forward, `Y = 0` tire bottoms), sculpted front fascia/visor/grille/bullbar/`WP ND-4821` plate, metallic blue/gold/magenta livery, glowing `187 COLOMBO - NEGOMBO | කොළඹ - මීගමුව` LED board, RHD cockpit & 2+2 neon-lit cabin, and 6 cylindrical tires (dual rear) bound to `Wheel_FL`, `Wheel_FR`, `Wheel_RL`, `Wheel_RR`.
4. **Heavy Bus Physics & Controls:** 12,000 kg `VehicleBody3D` drives smoothly without jitter or flipping, shifts through 6 gears (auto & manual `M`), simulates air brake PSI drop/recharge, toggles headlights (`L`), turn signals (`Z`/`X`), and left-side doors (`O`), and supports keyboard + gamepad.
5. **All 6 Cameras & Live HUD:** `C` and `1–6` switch cleanly among Driver Cockpit (RHD), Close Dash, Chase, Exterior Orbit, Passenger Cabin, and Free Camera; HUD accurately displays live speed, RPM, gear, fuel, temp, air PSI, camera mode, and English/Sinhala location banner.
6. **Verified Gameplay Video & Keyframes:** `artifacts/phase1_gameplay.mp4` exists, is 10–12s at 1280×720 30fps H.264, visually shows smooth driving through chase, RHD cockpit, and sweeping exterior orbit views, and keyframe screenshots `artifacts/phase1_*.png` are generated and visually verified.
