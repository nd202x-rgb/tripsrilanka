# Phase 2 Specification: Authentic Sri Lankan Fleet & Soundscape

**Project:** Sri Lanka Driving Simulator  
**Engine:** Godot 4.3.stable (`GL Compatibility` renderer, `1280×720` base viewport)  
**Target Directory:** `/home/ubuntu/repos/sri-lanka-driving-sim`  
**Prerequisite:** Phase 1 Colombo–Negombo A3 Highway open-world, `ashok_leyland_viking.glb`, 6-camera `CameraRig`, and `Phase1HUD` must remain fully intact and operational.  
**Licensing Constraint:** Commercially permissive tools & libraries only — Godot 4.3 (MIT), Python 3 stdlib (PSF), `numpy` (BSD-3), `scipy` (BSD-3), `Pillow` (HPND/MIT-CMU), `trimesh` (MIT), `pygltflib` (MIT), and `ffmpeg` (for gitignored gameplay review MP4s only). No plain primitive boxes/cubes for vehicles; every vehicle must be a sculpted, multi-part, PBR-textured `.glb`.

---

## 1. Red SLTB / CTB Bus (`assets/models/vehicles/sltb_red_bus.glb`)

**Generator Script:** `tools/build_sltb_bus.py`  
**Texture Directory:** `assets/textures/vehicles/sltb_bus/`

### 1.1 Coordinate System & Exact Proportions
- **Dimensions:** `10.00 m` Length (`Z` from `-5.00` front bumper to `+5.00` rear bumper) × `2.44 m` Width (`X` from `-1.22` to `+1.22`) × `3.15 m` Height (`Y` from `0.00` tire contact patch to `3.15` roof vent crown).
- **Orientation:** Forward = `-Z`, Up = `+Y`, Right = `+X` (Right-Hand Drive).
- **Ground Clearance:** All 6 tire bottoms sit cleanly at `Y = 0.00 m`; cabin floor deck at `Y = 0.90 m`; wheel wells sculpted to clear `0.48 m` radius tires with full suspension travel.

### 1.2 Iconic SLTB / CTB Livery & Procedural PBR Textures (`assets/textures/vehicles/sltb_bus/`)
1. `sltb_livery_albedo.png` (`2048×1024`):
   - Classic Sri Lanka Transport Board crimson red body (`#B81D24` with subtle metallic/weathered sheen and panel seam lines).
   - Crisp golden-yellow (`#F2C230`) and off-white (`#F5F5F0`) horizontal belt stripes running cleanly along both sides and front/rear aprons.
   - Painted SLTB / CTB crest medallion and depot markings (`SLTB  •  COLOMBO DEPOT` / `ශ්‍රී ලංගම  •  කොළඹ ඩිපෝව`) on both flanks.
   - Lower charcoal-grey/maroon rocker skirt and realistic riveted body panel seams.
2. `sltb_destination_board.png` (`1024×256`):
   - Classic painted/backlit SLTB destination board mounted above the front windshield displaying **`240 COLOMBO - NEGOMBO | SLTB`** (with Sinhala subtitle `කොළඹ - මීගමුව | ශ්‍රී ලංගම`) in high-contrast amber/white on deep black/crimson background.
3. `sltb_license_plate_front.png` & `sltb_license_plate_rear.png` (`512×128`):
   - Authentic Sri Lankan Western Province registration plate **`WP NA-3104`** (white front plate / yellow rear plate, bold black embossed lettering, `WP` province badge).
4. `sltb_dashboard_gauges.png` (`1024×512`):
   - Classic rugged analog SLTB instrument cluster: speedometer (`0–100 km/h`), tachometer (`0–2600 RPM`), dual air-brake pressure gauges (`0–120 PSI`), coolant temperature, fuel level, and warning lamps.
5. `sltb_seat_vinyl.png` (`512×512`):
   - Classic SLTB brown/maroon stitched vinyl upholstery texture with subtle grain and piping.

### 1.3 Sculpted Exterior Geometry
- **Front Fascia:**
  - Slightly raked utilitarian steel/fiberglass SLTB nose (`Z ≈ -4.85` to `-5.00`) with rounded corners, split/dual panoramic front windshields with thick black rubber gaskets and dual wipers.
  - Recessed horizontal slatted steel radiator grille with central SLTB badge plate.
  - Iconic **twin round headlights** (two per side or classic large round pods with chrome bezels, `Headlights` node) + flanking **amber turn-signal indicators** (`Amber_Indicators` node) + roof clearance marker lamps.
  - Rugged heavy-duty black/crimson steel front bumper with tow hooks and front `WP NA-3104` license plate.
- **Roof, Sides & Doors:**
  - Extended steel-stalk exterior RHD wing mirrors on both left and right A-pillars.
  - Recessed side passenger windows with dark-tinted glass, horizontal sliding window sashes, and brushed aluminum/black frames.
  - Two left-side (`-X`) passenger doors (`Door_Front`, `Door_Rear`) with recessed entry steps that animate open/closed via `door_toggle` (`O`).
  - Sculpted roof ventilation hatches/scoops (3–4 raised vents along roof centerline) and side rain-drip rails.
- **Rear Fascia:**
  - Recessed rear window, vertical stacked rear taillight clusters (`Rear_Taillights` node: brake red, indicator amber, reverse white), rear engine access louvers, heavy steel rear bumper, and yellow `WP NA-3104` plate.

### 1.4 Detailed Right-Hand Drive (RHD) Interior
- **RHD Driver Cockpit (`+X` side, `X ≈ +0.70, Z ≈ -4.15`):**
  - High-back brown/maroon vinyl driver seat, tilted large-diameter 3-spoke heavy bus steering wheel (`SteeringWheel` node, tilted `-32°` for unobstructed gauge visibility, rotates with steering input), long floor-mounted steel gear lever with shift knob, handbrake lever, and wraparound steel dashboard housing the analog gauge cluster (`sltb_dashboard_gauges.png`).
- **Passenger Cabin:**
  - Classic SLTB 2+2 rows of brown/maroon vinyl seats on tubular steel frames + 5-across rear bench seat.
  - Vertical floor-to-ceiling brushed-steel stanchion grab poles, overhead horizontal aisle handrails, and hanging commuter straps.
  - Ribbed dark rubber aisle flooring, cream/off-white upper side-wall paneling, and warm dome ceiling lights.

### 1.5 Wheels & Exact Node Naming Contract
- **6 Detailed Cylindrical Wheels (dual rear tires) grouped under 4 required parent nodes:**
  - `Wheel_FL` at `(-0.98, 0.48, -3.02)` — single front tire (`radius = 0.48 m`, width `0.28 m`), sculpted tread, lug-nut hub, painted silver/red-accent steel rim.
  - `Wheel_FR` at `(+0.98, 0.48, -3.02)` — single front tire.
  - `Wheel_RL` at `(-0.85, 0.48, +2.35)` — **dual rear tires** (pair of tires + deep-dish heavy rim & brake drum).
  - `Wheel_RR` at `(+0.85, 0.48, +2.35)` — **dual rear tires**.
- **Interactive Bindable Node Names:** `Wheel_FL`, `Wheel_FR`, `Wheel_RL`, `Wheel_RR`, `SteeringWheel`, `Door_Front`, `Door_Rear`, `Headlights`, `Rear_Taillights`, `Amber_Indicators`.

---

## 2. Bajaj RE Three-Wheeler Tuk-Tuk (`assets/models/vehicles/bajaj_re_tuktuk.glb`)

**Generator Script:** `tools/build_bajaj_tuktuk.py`  
**Texture Directory:** `assets/textures/vehicles/bajaj_tuktuk/`

### 2.1 Coordinate System & Exact Proportions
- **Dimensions:** `2.68 m` Length (`Z` from `-1.34` front bumper to `+1.34` rear bumper) × `1.32 m` Width (`X` from `-0.66` to `+0.66`) × `1.72 m` Height (`Y` from `0.00` tire contact patch to `1.72` roof rack/canopy crown).
- **Orientation:** Forward = `-Z`, Up = `+Y`, Right = `+X` (central driver position, `X = 0.0`).
- **Ground Clearance:** All 3 tire bottoms sit cleanly at `Y = 0.00 m`; floor pan at `Y = 0.34 m`.

### 2.2 Authentic Sri Lankan Taxi Livery & Procedural PBR Textures (`assets/textures/vehicles/bajaj_tuktuk/`)
1. `tuktuk_livery_albedo.png` (`1024×1024`):
   - Vibrant Sri Lankan metered-taxi livery: glossy crimson red (`#D11D27`) primary body with emerald green (`#0E8A4E`) and golden yellow (`#F5C41E`) racing stripes, pinstripe borders, and subtle Sri Lankan decorative scrollwork.
2. `tuktuk_visor_sticker.png` (`1024×256`):
   - Iconic top windshield visor banner displaying **`METER TAXI  •  HIRE`** in bold golden-yellow & white lettering on emerald/red band with subtle Sinhala accent (`මීටර් ටැක්සි`).
3. `tuktuk_license_plate_front.png` & `tuktuk_license_plate_rear.png` (`512×128`):
   - Authentic Sri Lankan three-wheeler Western Province plate **`WP AAE-7291`** (white front / yellow rear, bold black embossed characters).
4. `tuktuk_dashboard_meter.png` (`1024×512`):
   - Central scooter-style analog speedometer dial (`0–80 km/h`) + glowing green 7-segment **digital fare meter display** (`FARE Rs. 100.00 | 0.0 km | HIRE`) + ignition/choke/headlight switch markings.
5. `tuktuk_canopy_canvas.png` (`512×512`):
   - Woven matte black/charcoal waterproof canvas fabric texture with subtle stitching seams.
6. `tuktuk_seat_cushion.png` (`512×512`):
   - Colorful patterned Sri Lankan tuk-tuk vinyl seat upholstery (deep maroon/red with diamond quilting & yellow piping).

### 2.3 Sculpted Exterior Geometry
- **Front Cowl, Fork & Lighting:**
  - Iconic curved/rounded Bajaj RE pressed-steel front nose cowl sweeping cleanly over a sculpted front mudguard/fender above the single central front wheel & telescopic steering fork.
  - Iconic **round central headlight** (`Headlights` node) recessed in a chrome bezel + **twin flanking amber turn indicators** (`Amber_Indicators` node).
  - Chrome/black tubular front bumper bar with corner guards and front `WP AAE-7291` license plate.
  - Curved wraparound tinted front windshield in a black rubber seal with single articulated wiper blade and `METER TAXI - HIRE` upper visor decal.
- **Canopy Roof, Open Sides & Rear Engine Bay:**
  - Matte black/charcoal sloped canvas canopy roof stretched over a visible tubular steel roll-cage/frame (`Y ≈ 1.56–1.68 m`), with authentic **open passenger sides** (low steel side sills and grab handles) and a rear canvas flap featuring a clear inset rear window.
  - Chrome roof carrier rack and subtle Sri Lankan decorative tassels/mini-flag accent.
  - Sculpted rear metal body tub with horizontal **rear engine cooling louvers**, chrome rear bumper guard, twin rectangular taillight/brake/indicator pods (`Rear_Taillights` node), exhaust muffler pipe, and yellow `WP AAE-7291` rear plate.

### 2.4 Detailed Tuk-Tuk Interior
- **Central Driver Station (`X = 0.0, Z ≈ -0.45`):**
  - Sculpted central driver saddle/seat with backrest.
  - Authentic **scooter handlebar** (`Handlebar` / `SteeringWheel` node) with black rubber twist-grip throttle, clutch/gear grip, brake lever, and central column — rotates smoothly around the steering fork axis with steering input.
  - Compact curved steel dashboard featuring the analog speedometer dial and a raised **green backlit digital fare meter box** (`tuktuk_dashboard_meter.png`).
  - Interior rearview mirror mounted at top of windshield frame + left/right exterior wing mirrors on stalks.
- **Rear Passenger Compartment (`Z ≈ +0.45`):**
  - Wide cushioned colorful rear passenger bench seat (`tuktuk_seat_cushion.png`) with reclined backrest, side armrests, and tubular grab bar behind the driver seat.

### 2.5 Wheels & Exact 3-Wheel Node Naming Contract
- **3 Detailed Cylindrical Wheels (`radius = 0.22 m`, width `0.13 m`) with sculpted tread, pressed-steel rims, and hub caps:**
  - `Wheel_F` at `(0.00, 0.22, -0.96)` — single central steerable front wheel.
  - `Wheel_RL` at `(-0.56, 0.22, +0.76)` — rear-left drive wheel.
  - `Wheel_RR` at `(+0.56, 0.22, +0.76)` — rear-right drive wheel.
- **Interactive Bindable Node Names:** `Wheel_F`, `Wheel_RL`, `Wheel_RR`, `SteeringWheel` (or `Handlebar` alias bound identically), `Headlights`, `Rear_Taillights`, `Amber_Indicators`.

---

## 3. Authentic Sri Lankan Vehicle & Ambience Soundscape

**Generator Script:** `tools/generate_audio.py`  
**Output Directory:** `assets/audio/`  
**Format:** Clean 16-bit signed PCM, `44100 Hz`, mono (vehicle/SFX) or stereo (ambience), zero DC offset, peak-normalized (`-1.5 dBFS` to `-3 dBFS`), and seamlessly crossfaded at loop boundaries for all looping tracks. Synthesized exclusively with Python `numpy` + `scipy` (no external downloads).

### 3.1 Required Synthesized WAV Assets (11 files)
| File | Loop | Duration | Synthesis Characteristics |
|---|---|---|---|
| `assets/audio/ashok_leyland_diesel.wav` | Yes | ~3.0 s | Deep heavy 6-cylinder turbocharged diesel rumble (fundamental ~38–55 Hz + firing harmonics + subtle turbo whistle & mechanical clatter). |
| `assets/audio/sltb_diesel.wav` | Yes | ~3.0 s | Classic raw naturally-aspirated/older SLTB heavy diesel thrum (throatier low-mid exhaust resonance, rougher mechanical rattle). |
| `assets/audio/tuktuk_engine.wav` | Yes | ~2.5 s | Signature 2-stroke / compact 4-stroke Bajaj RE three-wheeler putt-putt buzz (raspy 90–140 Hz pulse train, bright exhaust pop harmonics). |
| `assets/audio/car_engine.wav` | Yes | ~2.5 s | Smooth 4-cylinder petrol commuter car engine purr (for Phase 3/4 traffic & car fleet readiness). |
| `assets/audio/air_brake.wav` | No | ~0.85 s | Sharp pneumatic air-brake release hiss ("PSSSSSHHT!") — band-passed white/pink noise burst with fast attack and exponential pressure-bleed decay. |
| `assets/audio/bus_air_horn.wav` | No | ~1.4 s | Iconic Sri Lankan multi-tone musical/dual-trumpet bus air horn (bright harmonic brass chord ~415 Hz / 523 Hz / 622 Hz with vibrant air-reed timbre). |
| `assets/audio/tuktuk_horn.wav` | No | ~0.55 s | Snappy twin-beep high-pitched Bajaj RE piezo/disc horn ("PEEP-PEEP!" ~680 Hz + 860 Hz sharp square-filtered harmonics). |
| `assets/audio/door_open.wav` | No | ~0.95 s | Pneumatic/mechanical bus door slide & latch clunk (brief air puff + metallic sliding rail friction + rubber thud). |
| `assets/audio/bell_ding.wav` | No | ~0.65 s | Classic Sri Lankan bus conductor stop bell ("DING-DING!" — bright inharmonic metallic bell partials ~1850 Hz, 3420 Hz, 5180 Hz with crisp chime decay). |
| `assets/audio/street_ambience.wav` | Yes | ~6.0 s | Tropical Colombo coastal & urban soundscape: gentle Indian Ocean surf wash, distant traffic murmur, subtle tropical bird/crow calls, warm humid breeze. |
| `assets/audio/rain_loop.wav` | Yes | ~5.0 s | Tropical Sri Lankan monsoon rain patter (layered filtered noise droplets + soft roof-tin/asphalt wash). |

### 3.2 `AudioManager` Autoload (`scripts/autoload/audio_manager.gd`)
- Registered in `project.godot` under `[autoload]` as:
  `AudioManager="*res://scripts/autoload/audio_manager.gd"`
- Respects `GameState.master_volume`, `GameState.engine_volume`, and `GameState.ambience_volume`.
- **Managed `AudioStreamPlayer` Channels:**
  1. `engine_player`: Continuous looping engine stream switched automatically per active vehicle (`ashok_leyland_viking` → `ashok_leyland_diesel.wav`, `sltb_red_bus` → `sltb_diesel.wav`, `bajaj_re_tuktuk` → `tuktuk_engine.wav`).
     - Real-time `update_engine(rpm, idle_rpm, redline_rpm, throttle, speed_kmh)`: smoothly modulates `pitch_scale` (`~0.72` at idle up to `~1.85` near redline for buses; `~0.78` to `~2.15` for tuk-tuk) and `volume_db` (louder under throttle load, softer at coast/idle).
  2. `horn_player`: Triggered on `horn` (`H`) press/hold; selects `bus_air_horn.wav` for buses and `tuktuk_horn.wav` for Bajaj RE Tuk-Tuk.
  3. `sfx_air_brake_player`: Triggered automatically when a bus (`has_air_brakes == true`) releases a heavy brake application (`brake > 0.35` held for `>= 0.25s`, with cooldown `1.2s`).
  4. `sfx_door_player`: Plays `door_open.wav` when `toggle_doors()` is invoked on a bus.
  5. `sfx_bell_player`: Plays `bell_ding.wav` when `bell_ding` (`B`) is pressed or during bus-stop departure cues.
  6. `ambience_player`: Loops `street_ambience.wav` continuously at `GameState.ambience_volume`.
  7. `rain_player`: Loops `rain_loop.wav` with smooth volume fade (`set_rain_intensity(0.0..1.0)`).
- Must fail gracefully if running under `--audio-driver Dummy` in headless Linux tests (zero errors or null-stream crashes).

---

## 4. Vehicle Physics Profiles & Live Fleet Switching

### 4.1 `VehicleSpecs` (`scripts/vehicles/vehicle_specs.gd`)
Extend `VehicleSpecs.get_spec(vehicle_id)` with complete, distinct profiles for all 3 vehicles plus helper `get_fleet_order() -> PackedStringArray` returning `["ashok_leyland_viking", "sltb_red_bus", "bajaj_re_tuktuk"]`:

| Parameter | `ashok_leyland_viking` | `sltb_red_bus` | `bajaj_re_tuktuk` |
|---|---|---|---|
| **Display Name** | Ashok Leyland Viking Private Bus | SLTB Red Bus (Colombo Depot) | Bajaj RE Three-Wheeler Tuk-Tuk |
| **Route / Sub-label** | `ROUTE 187 • PRIVATE EXPRESS` | `ROUTE 240 • SLTB COLOMBO DEPOT` | `COLOMBO METER TAXI • HIRE` |
| **Model Path** | `res://assets/models/vehicles/ashok_leyland_viking.glb` | `res://assets/models/vehicles/sltb_red_bus.glb` | `res://assets/models/vehicles/bajaj_re_tuktuk.glb` |
| **Mass (`mass_kg`)** | `12000.0` | `11500.0` | `420.0` |
| **Center of Mass** | `(0.0, 0.62, 0.0)` | `(0.0, 0.60, 0.0)` | `(0.0, 0.34, 0.08)` |
| **Collision Size / Offset** | `(2.42, 2.48, 10.10)` / `(0, 1.72, 0)` | `(2.38, 2.42, 9.75)` / `(0, 1.66, 0)` | `(1.24, 1.38, 2.52)` / `(0, 0.92, 0)` |
| **Wheel Layout** | 4 `VehicleWheel3D` (6 tires, dual rear) | 4 `VehicleWheel3D` (6 tires, dual rear) | **3 `VehicleWheel3D`** (`Wheel_F` front steer, `Wheel_RL`/`Wheel_RR` rear drive) |
| **Wheel Radius / Rest / Travel** | `0.50 / 0.28 / 0.24` | `0.48 / 0.27 / 0.23` | `0.22 / 0.14 / 0.12` |
| **Suspension Max Force** | `95000.0` | `90000.0` | `8500.0` |
| **Wheel Roll Influence** | `0.14` | `0.16` | `0.24` (lively, authentic 3-wheeler body roll without flipping) |
| **Transmission** | 6-speed (`[3.80, 2.35, 1.55, 1.12, 0.86, 0.68]`) | **5-speed** (`[4.10, 2.48, 1.58, 1.08, 0.78]`) | **4-speed** (`[3.65, 2.15, 1.38, 0.95]`) |
| **Idle / Redline RPM** | `650 / 2600` | `620 / 2450` | `1100 / 6200` |
| **Max Speed (`km/h`)** | `92.0` | `82.0` | `60.0` |
| **Base Traction Force** | `22500.0` | `21800.0` | `1450.0` |
| **Max Brake / Handbrake** | `420.0 / 520.0` | `400.0 / 500.0` | `42.0 / 55.0` |
| **Air Brakes / Doors** | `has_air_brakes = true`, `has_doors = true` | `has_air_brakes = true`, `has_doors = true` | `has_air_brakes = false`, `has_doors = false` |
| **Steer (Low / High / Speed)** | `0.48 / 0.18 / 2.4` | `0.50 / 0.19 / 2.3` | **`0.68 / 0.28 / 3.8`** (nimble tight turning radius!) |
| **Audio Engine / Horn** | `ashok_leyland_diesel` / `bus_air_horn` | `sltb_diesel` / `bus_air_horn` | `tuktuk_engine` / `tuktuk_horn` |
| **Cockpit Camera (`pos` / `look`)** | `(0.72, 1.96, -3.86)` / `(0.72, 1.48, -14.0)` | `(0.70, 1.92, -3.72)` / `(0.70, 1.46, -14.0)` | **`(0.0, 1.24, -0.32)` / `(0.0, 0.98, -8.0)`** (center handlebar + meter view!) |
| **Chase Camera (`offset` / `look`)** | `(0.0, 4.15, 11.4)` / `(0.0, 2.05, -2.5)` | `(0.0, 4.05, 11.0)` / `(0.0, 1.98, -2.4)` | `(0.0, 1.92, 4.10)` / `(0.0, 0.92, -1.2)` |
| **Orbit Camera (`center` / `radius`)** | `(0.0, 1.75, 0.0)` / `11.0` | `(0.0, 1.68, 0.0)` / `10.6` | `(0.0, 0.86, 0.0)` / `3.65` |
| **Cabin Camera (`pos` / `look`)** | `(0.0, 2.20, 0.45)` / `(0.0, 1.94, -5.2)` | `(0.0, 2.12, 0.40)` / `(0.0, 1.88, -5.0)` | `(0.0, 1.18, 0.46)` / `(0.0, 0.98, -3.5)` (rear passenger bench view!) |

### 4.2 `VehicleController` Updates (`scripts/vehicles/vehicle_controller.gd`)
- Support both 4-wheel buses (`Wheel_FL`, `Wheel_FR`, `Wheel_RL`, `Wheel_RR`) and 3-wheel tuk-tuks (`Wheel_F`, `Wheel_RL`, `Wheel_RR`):
  - `_bind_model_nodes()` binds `"Wheel_F"` in `wheel_visuals` and `"Handlebar"` (as alias to `steering_wheel_node` when present).
  - `_animate_visuals()` treats `"Wheel_F"` as a front steerable wheel (`is_front = w_name in ["Wheel_FL", "Wheel_FR", "Wheel_F"]`).
  - For tuk-tuk handlebar (`steering_axis == "y"`), rotate around local `+Y` (`current_steer * 1.0`); for bus steering wheel (`steering_axis == "z"`), keep existing tilted `+Z` rotation (`current_steer * 4.8`).
- Cleanly remove previous `HeadlightLeft` / `HeadlightRight` / `HeadlightCenter` `SpotLight3D` nodes when `setup_vehicle()` is called again during live switching, and position headlights from `spec["headlight_positions"]` (1 central headlight for tuk-tuk, 2 headlights for buses).
- Support variable transmission gear counts (`gear_ratios.size()` — 4, 5, or 6 gears) and per-vehicle `upshift_speeds` / `downshift_speeds` from `spec`.
- Read `suspension_max_force` and `wheel_roll_influence` per vehicle from `spec` (preventing 95,000 N bus springs from launching a 420 kg tuk-tuk!).
- Integrate with `AudioManager`:
  - Call `AudioManager.set_vehicle_profile(vehicle_id)` on `setup_vehicle()`.
  - Call `AudioManager.update_engine(rpm, idle_rpm, redline_rpm, throttle_in, speed_kmh)` every physics step.
  - Trigger `AudioManager.set_horn(horn_active)` on horn input.
  - Track heavy brake duration (`brake_in > 0.35`) and call `AudioManager.play_air_brake()` on release when `spec.get("has_air_brakes", true)` is true.
  - Call `AudioManager.play_door()` on `toggle_doors()` when `has_doors` is true.
  - Call `AudioManager.play_bell()` on `bell_ding` (`B`) input.
- Include `vehicle_id`, `vehicle_name`, `route_label`, `idle_rpm`, `redline_rpm`, and `has_air_brakes` in `get_telemetry()`.

### 4.3 Live Fleet Switching & HUD / Camera Adaptation
- **Input Action:** Add `vehicle_switch` bound to **`V`** (keycode `86`) and `bell_ding` bound to **`B`** (keycode `66`) in `project.godot`.
- **`main_game.gd`:** Pressing `V` cycles `ashok_leyland_viking` → `sltb_red_bus` → `bajaj_re_tuktuk` → `ashok_leyland_viking`:
  - Saves current world position (clamped safely to road surface `Y + 0.12 m`) and forward heading, zeroes `linear_velocity` and `angular_velocity`, calls `vehicle.setup_vehicle(next_id)`, updates `GameState.selected_vehicle_id`, re-attaches `camera_rig.attach_to_vehicle(vehicle)`, and refreshes HUD.
- **`camera_rig.gd`:** Lower minimum `EXTERIOR_ORBIT` zoom clamp from `6.0` to `2.4` so the compact Bajaj RE Tuk-Tuk (`orbit_radius = 3.65 m`) frames crisply without clipping or being too distant.
- **`phase1_hud.gd`:**
  - Dynamically update `_rpm_bar.min_value` and `_rpm_bar.max_value` from `idle_rpm` / `redline_rpm` in telemetry.
  - Display active vehicle name & route label in the top banner (`_loc_sub`).
  - When `has_air_brakes == false` (Tuk-Tuk), display `METER Rs.100` (or `HYD BRAKE OK`) instead of `AIR 114 PSI` and omit `DOORS` from `_aux_label`, while displaying `[V] Switch Fleet` hint.

---

## 5. Phase 2 Automated Gameplay Video & Keyframe Evidence

**Capture Scene & Script:** `scenes/record_phase2.tscn` + `scripts/record_phase2.gd`  
**Output Video:** `artifacts/phase2_gameplay.mp4` (`1280×720`, `30 fps`, `12.0 seconds` / `360 frames`, H.264 `yuv420p` + AAC synthesized audio track muxed via `ffmpeg`).

### 5.1 Choreographed 12-Second Timeline (360 frames @ 30 FPS)
1. **`0.0s – 4.0s` (Frames `0–119`): Red SLTB Bus on Colombo–Negombo A3 Highway**
   - `0.0s – 2.2s`: Third-Person Chase (`Cam 3`) showing the crimson SLTB bus accelerating smoothly along the left-hand A3 highway past Galle Face / Colombo Fort with headlights, destination board (`240 COLOMBO - NEGOMBO | SLTB`), and dual rear wheels rolling cleanly.
   - `2.2s – 4.0s`: First-Person RHD Driver Cockpit (`Cam 1`) showcasing the rotating steering wheel, analog SLTB gauges, windshield view of Colombo Fort, and live HUD telemetry (5-speed shifting + air-brake PSI).
2. **`4.0s – 9.0s` (Frames `120–269`): Bajaj RE Three-Wheeler Tuk-Tuk in Colombo Fort / Pettah**
   - `4.0s – 5.8s`: Third-Person Chase (`Cam 3`) showing the nimble red/emerald/yellow Bajaj RE Tuk-Tuk zipping along Colombo Fort / Pettah with crisp 3-wheel suspension & cornering roll.
   - `5.8s – 7.4s`: Central Handlebar & Fare-Meter Cockpit (`Cam 1`) showing the scooter handlebar turning, analog speedo, glowing green digital fare meter box, `METER TAXI - HIRE` visor, and Colombo Fort street ahead.
   - `7.4s – 9.0s`: Hero Exterior Orbit (`Cam 4`, radius `~3.6 m`) sweeping around the moving Tuk-Tuk to showcase the curved front cowl, single central front wheel & fork, round headlight, open sides, black canvas canopy, rear engine louvers, and `WP AAE-7291` plate.
3. **`9.0s – 12.0s` (Frames `270–359`): Sri Lankan Fleet Showcase on Colombo Road**
   - All 3 authentic Sri Lankan vehicles — **Ashok Leyland Viking Private Bus**, **Red SLTB Bus**, and **Bajaj RE Tuk-Tuk** — staged/cruising together along the Colombo A3 highway with a sweeping cinematic camera pass showcasing the complete Phase 2 fleet side-by-side!
4. **Audio Muxing:** Synthesize/mix a matching 12.0 s stereo WAV soundtrack from the actual generated `assets/audio/*.wav` files (`sltb_diesel.wav` + `bus_air_horn.wav` + `air_brake.wav` in 0–4s, `tuktuk_engine.wav` + `tuktuk_horn.wav` in 4–9s, `ashok_leyland_diesel.wav` + `bell_ding.wav` in 9–12s, layered over `street_ambience.wav`) and mux into `artifacts/phase2_gameplay.mp4` (`-c:v libx264 -pix_fmt yuv420p -c:a aac -b:a 128k`).

### 5.2 Required Keyframe Screenshots (`artifacts/`)
- `artifacts/phase2_sltb_chase.png` — Red SLTB Bus driving in third-person chase view on A3 highway.
- `artifacts/phase2_sltb_cockpit.png` — Red SLTB Bus RHD driver cockpit view with steering wheel & analog gauges.
- `artifacts/phase2_tuktuk_chase.png` — Bajaj RE Tuk-Tuk zipping along Colombo Fort / Pettah in chase view.
- `artifacts/phase2_tuktuk_cockpit.png` — Bajaj RE Tuk-Tuk central cockpit showing handlebar, speedo & green digital fare meter.
- `artifacts/phase2_tuktuk_hero.png` — Bajaj RE Tuk-Tuk front-3/4 hero exterior orbit shot showing 3-wheel geometry, livery & canopy.

---

## 6. Planned File Layout (Phase 2)

| Path | Responsibility |
|---|---|
| `tools/build_sltb_bus.py` | Procedural Python generator for `sltb_red_bus.glb` + 6 SLTB PBR textures. |
| `tools/build_bajaj_tuktuk.py` | Procedural Python generator for `bajaj_re_tuktuk.glb` + 6 Tuk-Tuk PBR textures. |
| `tools/generate_audio.py` | Procedural `numpy`/`scipy` synthesizer producing all 11 16-bit 44100 Hz PCM `.wav` files in `assets/audio/`. |
| `assets/models/vehicles/sltb_red_bus.glb` | Sculpted 10.0m Red SLTB bus with RHD cockpit, brown/maroon seats, and 6 wheels (`Wheel_FL/FR/RL/RR`). |
| `assets/models/vehicles/bajaj_re_tuktuk.glb` | Sculpted 2.68m Bajaj RE three-wheeler with canopy, handlebar, fare meter, and 3 wheels (`Wheel_F/RL/RR`). |
| `assets/audio/*.wav` | 11 synthesized Sri Lankan vehicle & ambience WAV assets. |
| `scripts/autoload/audio_manager.gd` | `AudioManager` autoload with RPM/throttle pitch modulation, horns, air brake hiss, door slide, bell ding, and ambience. |
| `scripts/vehicles/vehicle_specs.gd` | Extended specs for `ashok_leyland_viking`, `sltb_red_bus`, and `bajaj_re_tuktuk`. |
| `scripts/vehicles/vehicle_controller.gd` | Multi-vehicle 4-wheel & 3-wheel `VehicleBody3D` controller with `AudioManager` integration & live switching support. |
| `scripts/vehicles/camera_rig.gd` | Updated zoom range & seamless re-attachment on vehicle switch. |
| `scripts/ui/phase1_hud.gd` | Dynamic RPM range, active vehicle/route display, and Tuk-Tuk vs Bus metric adaptation. |
| `scripts/main_game.gd` | Live fleet switching via `V` (`vehicle_switch`) preserving road transform & HUD/audio binding. |
| `scenes/record_phase2.tscn` & `scripts/record_phase2.gd` | Automated 12s Phase 2 video & 5-keyframe screenshot recorder. |

---

## 7. Acceptance Criteria

1. **Red SLTB Bus Asset & Physics:** `assets/models/vehicles/sltb_red_bus.glb` exists, matches ~10.0m × 2.44m × 3.15m (`-Z` forward, `+Y` up, tire bottoms `Y = 0`), contains `Wheel_FL/FR/RL/RR` (6 dual-rear tires), `SteeringWheel`, `Door_Front`, `Door_Rear`, `Headlights`, `Rear_Taillights`, `Amber_Indicators`, displays crimson/yellow/white SLTB livery, `COLOMBO DEPOT`, `WP NA-3104`, `240 COLOMBO - NEGOMBO | SLTB`, and drives smoothly with 11,500 kg 5-speed air-brake physics.
2. **Bajaj RE Tuk-Tuk Asset & 3-Wheel Physics:** `assets/models/vehicles/bajaj_re_tuktuk.glb` exists, matches ~2.68m × 1.32m × 1.72m (`-Z` forward, `+Y` up, tire bottoms `Y = 0`), contains `Wheel_F`, `Wheel_RL`, `Wheel_RR` (`radius = 0.22 m`), curved front cowl/fork, round headlight, `WP AAE-7291`, `METER TAXI - HIRE`, canvas canopy, handlebar, green digital fare meter, rear bench, and drives smoothly on genuine 3-wheel `VehicleWheel3D` physics (420 kg, 4-speed, tight turning radius, center cockpit camera).
3. **Soundscape & `AudioManager`:** All 11 `.wav` files exist in `assets/audio/` as valid 16-bit PCM 44100 Hz WAVs with non-zero RMS and clean loop continuity; `AudioManager` is registered in `project.godot` and modulates engine pitch/volume by RPM & throttle, plays vehicle-appropriate horns, air brake hiss, door open, bell ding, and street ambience without errors.
4. **Live Fleet Switching & Zero Regression:** Pressing `V` cycles Ashok Leyland Viking → Red SLTB Bus → Bajaj RE Tuk-Tuk seamlessly in `main_game.tscn` without crashes, floating wheels, or broken cameras/HUD; all Phase 1 functionality remains intact.
5. **Gameplay Video & Keyframe Evidence:** `artifacts/phase2_gameplay.mp4` (`1280×720`, `30 fps`, `~12s`, H.264 + AAC audio) and all 5 keyframe screenshots (`phase2_sltb_chase.png`, `phase2_sltb_cockpit.png`, `phase2_tuktuk_chase.png`, `phase2_tuktuk_cockpit.png`, `phase2_tuktuk_hero.png`) are generated, visually verified, and kept gitignored.
