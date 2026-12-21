# Phase 3 Engineering & Art Specification

## Left-Hand Sri Lankan AI Traffic, Bus Routes, Passengers, Challenges + 3 Custom Modified Private Buses

**Project root:** `/home/ubuntu/repos/sri-lanka-driving-sim`  
**Engine:** Godot 4.3.stable, `GL Compatibility` desktop default, 1280×720 base viewport; Forward+/Vulkan remains an explicit experimental probe path but was rejected for final evidence after visual comparison
**Status:** Requirements elaboration for implementation  
**Hard preservation rule:** Phase 1 and Phase 2 gameplay must remain intact: Colombo–Negombo A3 world, Ashok Leyland Viking, red SLTB bus, Bajaj RE tuk-tuk, heavy vehicle physics, `AudioManager`, `GameState`, six-camera rig, HUD, doors, lights, indicators and `[V]` fleet switching.

---

## 1. Existing baseline discovered by inspection

Use these systems as the integration baseline rather than replacing them:

- `scripts/world/colombo_negombo_data.gd:4-6` defines `ROAD_WIDTH=14.0`, `LANE_OFFSET=3.5`, `SIDEWALK_WIDTH=2.6`.
- `scripts/world/colombo_negombo_data.gd:77-109` builds the continuous Colombo–Negombo `Curve3D` with gentle vertical tangents.
- `scripts/world/colombo_negombo_data.gd:119-153` already provides eight bus stops with curve offsets, trigger positions, shelter positions, left-side bay placement and LKR fare metadata.
- `scripts/world/colombo_negombo_data.gd:156-182` already provides traffic-light placement data for Fort, Pettah, Wattala, Ja-Ela, Katunayake and Negombo.
- `scripts/world/colombo_negombo_data.gd:185-189` already exposes the Ja-Ela railway crossing position.
- `scripts/world/colombo_negombo_data.gd:220-246` already defines `route_187`, `route_240` and `sltb_01`; Phase 3 must add the tuk-tuk job route/mode around this metadata rather than discard it.
- `scripts/vehicles/vehicle_specs.gd:7-12` currently has only three playable fleet IDs. Add the three custom buses here.
- `scripts/vehicles/vehicle_specs.gd:195-288` contains the proven heavy-bus physics/camera template for the Ashok Leyland Viking; use it as the base for custom bus specs.
- `scripts/vehicles/vehicle_controller.gd:138-179` recursively binds visual nodes, but currently recognizes only the combined `Amber_Indicators` mesh at lines 174-177. It must be extended for independent `Indicator_Left` and `Indicator_Right` meshes while retaining the legacy fallback.
- `scripts/autoload/game_state.gd:10-21` stores `selected_vehicle_id`, `selected_route_id`, `money_lkr` and owned vehicles. Register the new buses in ownership/customization dictionaries so they can be selected and saved.
- `scripts/autoload/game_state.gd:65-78` already implements `add_money()` and `spend_money()` and emits `money_changed`; passenger income must use these APIs.
- `scripts/ui/phase1_hud.gd:49-86` builds the existing top-center location/vehicle banner, and `scripts/ui/phase1_hud.gd:214-283` consumes telemetry. Extend it with a route/passenger panel without obscuring bottom-left camera controls or bottom-right instruments.
- `scripts/main_game.gd:15-38` is the main wiring point for world, player vehicle, camera and HUD; instantiate the traffic/route/passenger/challenge managers here and in the recording scene.
- `scripts/world/world_builder.gd:857-944` already builds static shelters, while `scripts/world/world_builder.gd:1191-1218` creates rails plus static raised crossing booms. Phase 3 should suppress/replace the duplicate static booms only, preserving rails, sleepers, warning furniture and the rest of Ja-Ela.
- `tools/build_private_bus.py:14-20` establishes vehicle authoring conventions: forward `-Z`, up `+Y`, right `+X`, tire bottoms at `Y=0`, RHD and exact wheel node names. All new vehicles must follow this.
- `tools/build_private_bus.py:82-186` demonstrates the expected original procedural PBR texture/LED-board pipeline using Pillow/numpy. Reuse techniques, not copied third-party imagery.

---

## 2. Licensing, source-control and quality constraints

1. Use only Godot 4.3 (MIT), Python 3 stdlib (PSF), numpy (BSD-3), scipy (BSD-3), Pillow (HPND/MIT-CMU), trimesh (MIT) and pygltflib (MIT).
2. ffmpeg may be used only to encode gitignored gameplay-review MP4s.
3. All liveries, badges, ornaments, lettering, signs, upholstery, dashboards and vehicle artwork must be generated procedurally in this repository. Do not copy manufacturer texture sheets, watermark-bearing images, “DC GAMES” materials, photos or copyrighted livery artwork.
4. Trademark-like vehicle names in this document identify visual archetypes/proportions only. Generated meshes and textures must be original simplified interpretations, not extracted or copied assets.
5. No vehicle may be a plain box/cube. Every vehicle needs multiple sculpted parts: shaped body shell, raked glazing, arches, pillars, bumpers, mirrors/lamps as appropriate, cylindrical wheels/tires, and interior or cabin cues.
6. Never commit `artifacts/`, `builds/`, `*.mp4`, `*.avi`, `*.exe`, `*.pck`, `*.zip` or other large evidence files. `.gitignore` must cover them.
7. Every `.gd` file must parse under Godot 4.3. Prefer typed variables and typed return values consistent with existing code.
8. Do not switch branches or delete unrelated project files.

---

## 3. New playable custom modified Sri Lankan private buses

### 3.1 Deliverables and generator architecture

Create `tools/build_custom_buses.py` as a procedural multi-bus generator. It must output:

- `assets/models/vehicles/silver_arrow_bus.glb`
- `assets/models/vehicles/emerald_express_bus.glb`
- `assets/models/vehicles/crimson_royal_bus.glb`
- Original PNG texture sets in `assets/textures/vehicles/custom_buses/<bus_id>/`

Implement shared helpers modeled on `tools/build_private_bus.py`:

- mesh primitive helpers for beveled/sculpted shells, curved polycubes, cylinders, tubes, torus trims, discs, wheel assemblies and glass panels;
- `make_pbr_material()` helper with albedo/metallic/roughness/emissive textures where needed;
- `add_mesh(scene, name, mesh, material, transform)` enforcing meaningful glTF node names;
- procedural 2048×1024 side-livery textures, 1024×256 LED boards, 512×256 plates, 512×512 interior fabric/curtain textures and gauge textures;
- deterministic seeds per bus so builds are reproducible.

### 3.2 Shared dimensional and rig contract

All three buses are full-size Sri Lankan private buses with subtle silhouette differences but common physics compatibility:

- Length approximately 10.35–10.55 m, width 2.42–2.50 m, height 3.15–3.32 m.
- Forward `-Z`, up `+Y`, right `+X`; RHD steering position on vehicle right (`+X`).
- Tire contact patches at `Y=0`; front wheel centers around `Z=-3.1`, rear around `Z=+2.4`.
- Sculpted aerodynamic/angled front fascia, roofline, side panels, wheel arches and rear cap; no flat single-box body.
- Four bindable wheel group nodes even if dual rear tires are modeled inside those groups: `Wheel_FL`, `Wheel_FR`, `Wheel_RL`, `Wheel_RR`.
- Cabin detail: dashboard, steering wheel, driver seat, passenger seats in rows, vertical stanchions, roof vents, interior light strips, floor and side-window glazing.
- Exterior detail: windshield, side glass, wipers, mirrors, front/rear bumpers, grille/intakes, roof marker lamps, headlights, taillights, mud flaps, license plates, rivets/panel seams and luggage-door hints.
- Doors on the Sri Lankan passenger/left side (`-X`); front and rear door meshes or a visually convincing front sliding door plus rear door detail.
- Separate independent amber/emissive meshes named exactly:
  - `Indicator_Left`
  - `Indicator_Right`
- Additional required bindable/visual names:
  - `SteeringWheel`
  - `Door_Front`
  - `Door_Rear`
  - `Headlights`
  - `Rear_Taillights`
- Keep `Amber_Indicators` absent or secondary in these new buses; controller fallback remains only for existing Phase 1/2 vehicles.
- LED destination boards must be emissive, legible in chase/cockpit cameras and use Sinhala/Tamil/English styling. Tamil text may be represented with legible Tamil Unicode if fonts support it; otherwise use Tamil-inspired decorative striping plus English/Sinhala text, never copied images.

### 3.3 `silver_arrow_bus` — Silver Arrow Luxury Edition

**File:** `assets/models/vehicles/silver_arrow_bus.glb`  
**Fleet ID:** `silver_arrow_bus`

Visual design:

- Metallic brushed-silver base generated with fine horizontal noise/scratch striations and anisotropic-looking panel variation.
- Bold electric-blue lightning-arrow swooshes beginning near the front wheel arch, breaking into sharp arrowheads along both side panels and repeating subtly on the front fascia.
- Thin cyan glow pinstripes outlining the arrows; avoid overly flat vector decals by layering highlight/shadow strips.
- Ornate procedural scrollwork trim around side windows and lower skirt: curled sinuous silver/white flourishes generated from Bézier/sine curves, culturally inspired but original.
- Small procedural Sri Lankan flag badge on front side panels near the driver/entry area; simplify lion/sword/border geometry into a readable badge rather than copying a bitmap.
- Dark privacy-tinted glazing with blue reflections and chrome/silver window frames.
- Luxury roof spoiler or low-profile roof pod, chrome mirror housings, polished wheel hubs and subtle blue underglow/interior neon.
- Front LED board text: **`187 SILVER ARROW LUXURY`**, with Sinhala/Tamil/English-style trilingual layout and cyan/amber dot-matrix illumination.
- Plate suggestion: `WP SA-1871` unless the art pipeline has already standardized another original plate.

Gameplay/physics:

- Premium express tuning: mass 11,700–12,100 kg, max speed 94–98 km/h, confident but heavy acceleration.
- Use heavy air brakes, six-speed bus gearing, bus camera positions, full doors and RHD cockpit.
- Route label default: `ROUTE 187 • SILVER ARROW LUXURY`.

### 3.4 `emerald_express_bus` — Emerald Express Modified Edition

**File:** `assets/models/vehicles/emerald_express_bus.glb`  
**Fleet ID:** `emerald_express_bus`

Visual design:

- Vibrant neon lime/emerald green body with glossy clearcoat-like low roughness.
- Purple, magenta and cyan airbrush graphics: layered feathered streaks, halftone splatter dots, curved speed ribbons and glow edges generated procedurally.
- Pleated green interior curtains visibly hanging behind side windows; curtains must be geometric ripples or highly convincing textured slats, not merely flat color.
- Roof-mounted speaker pods/horns and a multicolor LED/light-bar accent strip typical of modified private buses.
- Contrasting purple/black lower skirt, bright cyan grille accents, colored wheel-hub trims and decorative roof marker lamps.
- Required license plate: **`WP ND-8652`** front and rear.
- LED board text: **`240 EMERALD EXPRESS`** with trilingual styling and purple/green dot-matrix colors.
- Interior neon green/purple lighting, dark floor, patterned seats and visible passenger cabin.

Gameplay/physics:

- Sporty modified private-bus feel: mass 11,300–11,800 kg, max speed 96–100 km/h, slightly firmer suspension and quicker low-speed steering than Viking while preserving heavy-bus stability.
- Air brakes, doors, six cameras and RHD cockpit required.
- Route label default: `ROUTE 240 • EMERALD EXPRESS`.

### 3.5 `crimson_royal_bus` — Crimson Royal Special Edition

**File:** `assets/models/vehicles/crimson_royal_bus.glb`  
**Fleet ID:** `crimson_royal_bus`

Visual design:

- Deep fiery crimson-red base transitioning into black lower/rear panels, with layered gold flame livery along sides and front.
- Gold pinstripe trim around windows, wheel arches, grille, bumpers and roof edges.
- Stylized roof tiger-stripe treatment and an original tiger/lion-like royal emblem; make it stylized/procedural rather than copying a sports-team or brand logo.
- Red brow LED accents above the windshield and small amber/red roof marker lights.
- Front crest/badge reading **`SPECIAL`** or **`SPECIAL ROYAL`** in a gold shield/crown-like original emblem.
- Black-tinted windows with warm red/gold interior glow, ornate cabin lighting and dark red upholstery.
- License plate: `WP NC-9901` unless implementation standardizes another original Sri Lankan format.
- Emissive destination board: `SPECIAL COLOMBO - NEGOMBO` or route-specific `01 CRIMSON ROYAL SPECIAL` with trilingual ornamentation.

Gameplay/physics:

- Heavier ceremonial/special feel: mass 12,000–12,400 kg, max speed 88–94 km/h, smooth acceleration and strong brakes.
- Air brakes, doors, six cameras and RHD cockpit required.
- Route label default: `SLTB 01 • CRIMSON ROYAL SPECIAL` or `ROUTE 187 • CRIMSON ROYAL SPECIAL`; pick one and keep it consistent.

### 3.6 Vehicle registration requirements

Update `scripts/vehicles/vehicle_specs.gd`:

- Extend `get_fleet_order()` to exactly preserve existing IDs first, then append:
  1. `silver_arrow_bus`
  2. `emerald_express_bus`
  3. `crimson_royal_bus`
- Add complete specs for each bus, cloning/adapting the Viking heavy-bus wheel positions and camera blocks. Do not use placeholders.
- Collision sizes must match dimensions closely enough to prevent floating/clipping.
- `headlight_positions` must line up with generated lamp meshes.
- All three buses must have `has_air_brakes=true`, `has_doors=true`, `steering_axis="z"` and proper wheel traction/steering flags.

Update `scripts/autoload/game_state.gd`:

- Add all three IDs to `owned_vehicles` so they are playable during Phase 3 acceptance.
- Add bespoke customization defaults for paint, wheels, interior lighting and destination text.
- Preserve save migration: loading an old save without the new keys must merge/default them without crashing.

Update `scripts/vehicles/vehicle_controller.gd`:

- Add `indicator_left_mesh` and `indicator_right_mesh` variables.
- Bind exact node names `Indicator_Left` and `Indicator_Right` recursively.
- If both exist, blink only the active side. If absent, use existing `Amber_Indicators` fallback for Phase 1/2 vehicles.
- Preserve existing telemetry keys `indicator_left`, `indicator_right`, `doors_open`, headlights and door animation behavior.

---

## 4. Sculpted 3D Sri Lankan AI traffic fleet

### 4.1 Deliverables and generator architecture

Create `tools/build_traffic_vehicles.py`, outputting into `assets/models/traffic/`:

1. `toyota_prius.glb`
2. `suzuki_alto.glb`
3. `toyota_hiace.glb`
4. `lorry_truck.glb`
5. `motorcycle.glb`

Use the same permissive trimesh/pygltflib/Pillow/numpy pipeline. Vehicle glTF orientation must be forward `-Z`, up `+Y`, tire bottoms at `Y=0`. Each mesh must have named material/node groups, real circular wheels with hubs/tires, glass, lights, license plates and a plausible interior silhouette. Geometry may be low-poly enough for 24–28 concurrent AI vehicles but must be clearly sculpted.

### 4.2 Individual vehicle art requirements

#### `toyota_prius.glb` — hybrid hatchback archetype

- Dimensions: **4.48 m × 1.76 m × 1.48 m**.
- Aerodynamic pearl-white or silver hybrid hatchback silhouette.
- Sloping hood, sharply raked windshield, fastback roof, hatchback rear taper, body-colored bumpers and subtle side character lines.
- Four cylindrical wheels with alloy-style hubs, wheel arches, mirrors, door handles, thin headlights, red taillights and Sri Lankan plate.
- Emissive headlight/taillight materials sufficient for night/dusk readability.

#### `suzuki_alto.glb` — compact budget hatchback archetype

- Dimensions: **3.40 m × 1.48 m × 1.47 m**.
- Compact upright budget hatchback in bright Sri Lankan blue or red; generate multiple material color variants if efficient.
- Rounded nose, upright windshield, tall side glass, short rear hatch, small wheels, simple steel/alloy hubs, mirrors, bumpers, door seams, lamps and plate.
- Must not look like a generic cube; use sloped panels and curved/segmented shell pieces.

#### `toyota_hiace.glb` — commuter van archetype

- Dimensions: **4.70 m × 1.70 m × 1.98 m**.
- Classic white/silver Sri Lankan commuter van with boxy-but-sculpted proportions.
- Short sloped nose/cab-over transition, large windshield, long side windows, sliding-door seam, rear doors, roof edge trim and side stripe.
- Four wheels, mirrors, grille, headlights, taillights, bumpers, plate and visible interior seat rows.
- Optional small destination/hire sign in front window, generated procedurally.

#### `lorry_truck.glb` — Sri Lankan cargo lorry

- Dimensions: **6.20 m × 2.15 m × 2.75 m**.
- Cab-over cargo lorry with tall upright windshield and distinct cab/bed volumes.
- Painted wooden cargo bed represented by separate plank rails/side boards with procedural wood grain and colorful Sri Lankan painted trim.
- Canvas/tarpaulin arch or frame over bed using curved ribs plus semi-matte cloth material.
- Six-wheel visual layout is acceptable if rear duals are grouped; at minimum four clearly modeled wheel assemblies with heavy treads.
- Cab details: grille, mirrors, wipers, lamps, door seams, plate, fuel tank, exhaust pipe, mud flaps and decorative painted lettering/pinstripes.

#### `motorcycle.glb` — commuter motorcycle with rider

- Dimensions: **2.05 m × 0.72 m × 1.15 m**.
- Two in-line cylindrical wheels, front fork, frame, sculpted fuel tank, seat, rear rack/fender, handlebars, mirrors, headlight, taillight, exhaust and plate.
- Include a low-poly but articulated human-shaped helmeted rider: torso, helmet/head, arms angled to grips and legs bent toward pegs.
- Rider clothing should use bright Sri Lankan commuter colors; avoid a featureless crash-test dummy look.
- Must be stable visually even though AI motion is path-based rather than full motorcycle physics.

### 4.3 Reused traffic vehicles

AI traffic must also spawn existing/reused assets:

- `assets/models/vehicles/sltb_red_bus.glb`
- `assets/models/vehicles/bajaj_re_tuktuk.glb`
- occasional instances of the three custom buses

AI instances do not need full `VehicleBody3D` physics; use optimized kinematic/path-follow vehicles with simple collision avoidance logic. Visual wheels may rotate and steering may be approximated, but visual fidelity is required.

---

## 5. Left-hand Sri Lankan AI traffic system

Create `scripts/traffic/` with the following scripts and public contracts.

### 5.1 `traffic_light.gd`

Purpose: animated 3D signal poles controlling traffic behavior.

Implementation requirements:

- Use `ColomboNegomboData.get_traffic_light_positions()`.
- Required core junctions: Colombo Fort, Pettah, Wattala and Ja-Ela. Katunayake/Negombo may also be included because metadata exists.
- Construct each pole procedurally at runtime or in a scene: vertical steel pole, horizontal arm or vertical signal head, housing, red/amber/green lenses and small visors.
- Lens materials must be unique/emissive so only active state glows.
- Cycle exactly: **green 18 s → amber 3 s → red 14 s**.
- Maintain `state` as one of `GREEN`, `AMBER`, `RED`; expose `curve_offset`, approach direction and stop-line position.
- Desynchronize phase offsets slightly by junction to avoid all lights changing simultaneously.
- API:
  - `get_state() -> StringName`
  - `get_stop_pose(vehicle_direction_sign: int) -> Transform3D` or equivalent data
  - `signal state_changed(new_state: StringName)`

### 5.2 `railway_crossing.gd`

Purpose: animated Ja-Ela level crossing and train event.

Implementation requirements:

- Position from `ColomboNegomboData.get_railway_crossing_pos()`.
- Red/white striped barrier arms on both road sides, pivoting from vertical/open to horizontal/closed with smooth eased rotation.
- Flashing alternating red warning lamps and optional bell/clacker audio if a procedurally generated source exists or can be safely synthesized.
- Animated Sri Lankan train crossing perpendicular to the A3: locomotive plus 2–4 passenger carriages, blue/white/red or other original Sri Lankan railway-inspired livery, visible windows, wheels/bogies and headlights.
- Train may be procedural primitive-composite geometry but must be detailed enough to read as a train in the video.
- Crossing state machine: `OPEN → WARNING → CLOSING → CLOSED/TRAIN_PASSING → OPENING → OPEN`.
- Publish `is_closed_or_closing()` / `is_blocking()` and crossing curve offset for traffic queries.
- Remove or bypass only the static raised boom-arm duplication in `WorldBuilder`; keep rails/sleepers/shophouses/scenery intact.

### 5.3 `traffic_vehicle.gd`

Purpose: lightweight, art-driven moving AI vehicle.

Required exported/configured fields:

- `vehicle_kind` / model path
- `direction_sign` (`+1` northbound along increasing curve offset, `-1` southbound)
- `base_speed_kmh`
- `length_m`, `width_m`
- `lane_edge_bias`
- `driver_aggression` or similar small variation parameter

Movement model:

- Follow the shared A3 `Curve3D` using baked offsets.
- Correct Sri Lankan left-hand lane: for a vehicle moving in its chosen direction, offset toward the left side of its travel direction. Do not simply apply one fixed sign for both directions.
- Compute lane transform from curve tangent/right vector. Use lateral offsets around `±LANE_OFFSET` adjusted by lane-edge bias and vehicle width.
- Smoothly interpolate yaw to curve tangent; keep `Y` aligned to road height plus tiny suspension bob if inexpensive.
- Rotate visible wheels proportional to distance traveled. If steering wheels are identifiable, add slight visual steer angle.
- Use gentle acceleration/braking curves, not instant velocity jumps.

Behavior requirements:

- Forward scan 12–35 m depending on speed; brake smoothly behind slower vehicles or the player.
- Maintain at least a vehicle-length-dependent gap, with minimum around 2.5–4.5 m at low speed.
- Avoid collisions/pileups; if blocked, reach a complete stop rather than oscillating.
- Stop behind red-light stop lines and closed/closing railway barriers.
- Overtake slower lorries/tuk-tuks only when opposite-lane clearance is sufficient and no player/AI conflict exists; otherwise remain behind.
- Motorcycles/tuk-tuks hug the left lane edge and may filter gently past queued traffic where safe, but must not pass through solid vehicles.
- AI buses pause at bus stops for approximately 3–7 s with a small lateral pull-in bias.
- Player interaction: treat the player vehicle as a high-priority obstacle using its position, forward direction and approximate length; brake earlier when closing fast.

API:

- `set_traffic_context(manager)` or equivalent dependency injection
- `get_global_positions() -> Array[Vector3]` if needed
- `current_speed_kmh`
- `curve_offset`
- `direction_sign`

### 5.4 `traffic_manager.gd`

Purpose: spawning, lane bookkeeping, traffic-light/railway queries and minimap API.

Implementation requirements:

- Spawn **24–28** AI vehicles along both directions of the Colombo–Negombo A3.
- Density weighting: more vehicles near Colombo Fort/Pettah and lower density toward Katunayake/Negombo, while still seeding vehicles across the full corridor.
- Fleet mix recommendation for 26 vehicles:
  - 5 Prius-like hatchbacks
  - 5 Alto-like hatchbacks
  - 4 Hiace-like vans
  - 3 lorries
  - 4 motorcycles
  - 3 Bajaj RE tuk-tuks
  - 1–2 SLTB/private buses, occasionally one custom bus
- Use deterministic seed or serialized spawn table for reproducible recordings.
- Reuse the world curve from `WorldBuilder.get_road_curve()` rather than duplicating geometry.
- Track vehicles by lane/direction and sort by curve offset for efficient nearest-ahead queries.
- Recycle or wrap vehicles near corridor ends cleanly: either loop them to the opposite end off-camera or turn them around without visible popping.
- Provide obstacle/stop queries to each `TrafficVehicle`.
- Expose exactly or equivalently:
  - `get_nearby_vehicle_positions(center: Vector3 = Vector3.ZERO, radius: float = 250.0) -> Array[Vector3]`
- This API is a hard Phase 4 minimap dependency. If default arguments are problematic in typed GDScript, overload through optional parameters or a documented no-default signature plus wrapper.
- Keep AI cost low: target under ~2 ms/frame of AI logic on the shared VM for the expanded mixed fleet; renderer cost is separate.

---

## 6. Authentic Sri Lankan bus routes, passenger pickup and challenges

Create `scripts/gameplay/` with the following scripts.

### 6.1 `route_manager.gd`

Use `ColomboNegomboData.get_bus_stops()` and `ColomboNegomboData.get_routes()` as canonical inputs. Normalize/extend route definitions as needed.

Required modes/routes:

1. **`route_187`** — display `187 Colombo Fort – Katunayake – Negombo` / Route 187 express experience.
2. **`route_240`** — display `240 Pettah – Wattala – Ja-Ela – Negombo`.
3. **`sltb_01`** — display `SLTB 01 Express Colombo – Negombo`.
4. **`tuktuk_local`** — point-to-point tuk-tuk/taxi passenger jobs using short local origin/destination pairs rather than fixed bus bays.

Responsibilities:

- Select active route from `GameState.selected_route_id` or gameplay mode.
- Resolve ordered stop dictionaries and maintain `current_stop_index`.
- Expose active stop id/name/position/distance/fare and completion state.
- Emit signals:
  - `route_started(route_id)`
  - `stop_reached(stop_id)`
  - `passengers_processed(stop_id, boarded, alighted, fare_lkr)`
  - `route_completed(route_id, reward_lkr)`
- Handle loop/restart behavior: after final stop, award completion bonus and either terminate challenge mode or loop back with a clear HUD message.
- For `tuktuk_local`, spawn short pickup/dropoff jobs around Fort/Pettah/Wattala/Ja-Ela/Negombo using roadside positions, meter fare calculation and no bus-door requirement.

### 6.2 `passenger_system.gd`

Core experience: visible passengers, glowing pickup bays, door-triggered boarding and LKR economy.

Stop visuals:

- At the active next stop, render a glowing cyan/gold 3D ring or circular/oval bus-bay beacon around the trigger zone.
- Add vertical light shaft/holographic route marker or floating arrow so the bay is visible in traffic without looking like a sci-fi object out of place; use restrained Sri Lankan bus-stand colors.
- Ring should pulse gently and turn green/gold when the player is correctly positioned.
- Add animated waiting Sri Lankan passenger figures at bus stops: low-poly human-shaped models with heads, torsos, arms, legs, varied shirts/sarongs/sari-inspired colors, small idle sway/wave animations. They must be original procedural characters.
- Passengers should be clustered realistically at shelter positions, not inside the road.

Boarding rules:

- Conditions required for bus boarding:
  1. Player vehicle is a bus (`has_doors=true`).
  2. Player position lies inside active stop trigger radius/bay bounds.
  3. `speed_kmh < 4.5`.
  4. Doors are open (`doors_open`, toggled with `O`).
- When all conditions become true, start a short boarding sequence of 2–4 seconds.
- Animate passenger figures moving from shelter cluster toward the left-side front door and fading/despawning into the bus, or otherwise visibly board in a polished way.
- At appropriate stops, alight a subset of onboard passengers near the rear/front door before new passengers board.
- On completion:
  - play `AudioManager.play_bell()` exactly once for the stop processing event;
  - increment `passengers_onboard` by net boarded count;
  - increment `GameState.total_passengers_carried` by boarded count;
  - calculate realistic LKR fares from stop/route metadata and passenger count;
  - call `GameState.add_money(fare_total)`;
  - advance `RouteManager` to the next stop.
- Do not award money repeatedly while stationary. Gate each stop with a processed/cooldown state and require departure or next-stop advancement before retriggering.

Tuk-tuk jobs:

- Tuk-tuk passenger pickup does not require doors.
- Require stopped state near pickup marker, then passenger enters rear seat visually or fades in.
- Fare uses meter-style distance pricing, displayed in HUD and credited at dropoff.
- Reuse bell only if appropriate; otherwise use existing horn/door or a soft synthesized confirmation without adding copyrighted audio.

Public API:

- `get_route_status() -> Dictionary` containing at least:
  - `route_id`, `route_number`, `origin`, `destination`
  - `next_stop_id`, `next_stop_name`, `distance_m`
  - `passengers_onboard`, `passenger_capacity`
  - `income_lkr`, `wallet_lkr`
  - `can_board`, `boarding`, `prompt`
  - `route_completed`

### 6.3 `challenge_manager.gd`

Implement playable challenge modes with objective state, UI text, timers/scoring and LKR bonuses.

Required modes:

1. **Time Trial**
   - Player must complete selected route segment or full route within a target time.
   - Display countdown/elapsed time, next checkpoint and best-time state.
   - Award completion bonus scaled by remaining time.
2. **Smooth Passenger Transport**
   - Score smoothness using harsh acceleration/braking/steering events.
   - Penalize collisions/high-speed stop entries; reward gentle passenger stops and completed boarding.
   - Show smoothness percentage or rating.
3. **Precision Bus-Bay Parking**
   - At selected bus bays, grade lateral alignment, stopping position, speed and door-open timing.
   - Award bronze/silver/gold-style LKR bonuses and display immediate feedback.

API:

- `start_challenge(challenge_id: String)`
- `cancel_challenge()`
- `get_challenge_status() -> Dictionary`
- signals for start/complete/fail/score updates

### 6.4 HUD integration

Extend `scripts/ui/phase1_hud.gd` rather than creating an unrelated `driving_hud.gd`, unless a wrapper is absolutely necessary.

Add a sleek dark-glass blue-accent **top-center Route & Next-Stop Banner**. Because the existing location banner already occupies `offset_top 14..74`, either merge route data into a redesigned two-row top panel or place the route panel directly below at approximately `82..142` px, centered and width 560–700 px. It must not overlap:

- bottom-left camera/auxiliary strip (`phase1_hud.gd:87-113`)
- bottom-right instruments (`phase1_hud.gd:115-212`)

Banner content:

- Route number and `Origin → Destination`
- Next stop name + distance in metres/kilometres
- Passengers onboard/capacity
- Ticket income and wallet `Rs. / LKR`
- Contextual prompt, for example:
  - `PULL INTO STOP & PRESS [O] TO BOARD PASSENGERS`
  - `BOARDING PASSENGERS…`
  - `STOP COMPLETE — PROCEED TO NEXT STOP`
  - `TUK-TUK FARE: PICK UP PASSENGER`

Visual requirements:

- translucent dark navy glass panel, cyan/blue border accents, gold highlights for LKR, no giant opaque rectangle;
- font sizes readable at 1280×720;
- updates at 5–10 Hz or on state change to avoid label churn;
- graceful fallback in free-roam mode showing compact route/vehicle info.

### 6.5 Main scene integration

In `scripts/main_game.gd`:

- Instantiate `TrafficManager`, `RouteManager`, `PassengerSystem` and `ChallengeManager` after the world and player vehicle exist.
- Pass world curve/player references explicitly; avoid brittle global node searches.
- Connect route status to HUD updates.
- Ensure switching vehicles with `[V]` updates passenger-system eligibility: buses use door boarding, tuk-tuk uses hire jobs, ordinary behavior remains stable.
- Do not regress existing telemetry connection, six cameras, location tracking, spawn transform or vehicle switching.

---

## 7. Recording scene and evidence pipeline

### 7.1 Files

Create:

- `scenes/record_phase3.tscn`
- `scripts/record_phase3.gd`

Model the deterministic frame/choreography structure on `scripts/record_phase2.gd`, but replace Phase 2 content completely.

### 7.2 Output video

Create `artifacts/phase3_gameplay.mp4`:

- duration: **12 seconds**
- resolution: **1280×720**
- frame rate: **30 fps** (360 frames)
- codec/container: H.264 MP4, `yuv420p`
- muxed stereo audio: Sri Lankan diesel engine, horn, bell ding, ambience/traffic sounds generated from existing/procedural permissive audio assets
- no copyrighted music or copied sound effects

### 7.3 Required shot list

**0–4 s — Live traffic drive**

- Drive either Silver Arrow Luxury or Emerald Express through moving left-hand Sri Lankan traffic.
- Visible mix should include Prius, Alto, Hiace, lorry, motorcycle, SLTB bus and tuk-tuks as practical.
- Pass or approach a working traffic light with correct red/green behavior.
- Capture `artifacts/phase3_traffic_drive.png` around 1.5–3 s.

**4–8 s — Bus-stop pickup**

- Pull into a glowing Colombo Fort or Pettah bus-stop bay.
- Waiting passenger figures must be visible before arrival.
- Stop under 4.5 km/h, open left-side doors using the same `O` door system, show boarding/alighting figures.
- Bell ding, passenger count increase and LKR fare/wallet increment must be visible in HUD or otherwise verifiable.
- Pull back into traffic before the segment ends.
- Capture `artifacts/phase3_bus_stop_pickup.png` around 6–7.5 s.

**8–12 s — Custom bus and railway showcase**

- Present all three custom modified buses clearly enough to distinguish liveries:
  - Silver Arrow Luxury
  - Emerald Express Modified
  - Crimson Royal Special
- Show Ja-Ela railway crossing with lowering/flashing barriers and/or train plus AI traffic.
- Capture:
  - `artifacts/phase3_custom_buses.png`
  - `artifacts/phase3_railway_crossing.png`

If both showcase subjects cannot fit naturally in one continuous camera setup, use a quick cinematic cut at 8.5–9 s. Cuts are acceptable; popping/broken transforms are not.

### 7.4 Validation commands

Implementation documentation/scripts should support commands equivalent to:

```bash
python3 tools/build_custom_buses.py
python3 tools/build_traffic_vehicles.py
/home/ubuntu/.local/bin/godot4 --headless --path /home/ubuntu/repos/sri-lanka-driving-sim --quit
xvfb-run -a -s "-screen 0 640x360x24" /home/ubuntu/.local/bin/godot4 --path /home/ubuntu/repos/sri-lanka-driving-sim --rendering-method gl_compatibility --rendering-driver opengl3 scenes/validate_gameplay_smoke.tscn
# Experimental probe: use --rendering-method forward_plus --rendering-driver vulkan instead
/home/ubuntu/.local/bin/godot4 --headless --path /home/ubuntu/repos/sri-lanka-driving-sim scenes/record_phase3.tscn
ffmpeg -y -framerate 30 -i artifacts/phase3_frames/frame_%04d.png -i artifacts/phase3_audio.wav \
  -c:v libx264 -pix_fmt yuv420p -r 30 -c:a aac -shortest artifacts/phase3_gameplay.mp4
ffprobe -v error -show_entries format=duration -show_entries stream=codec_name,width,height,r_frame_rate artifacts/phase3_gameplay.mp4
```

Exact frame naming may differ, but validation must prove 12 s, 1280×720, 30 fps and H.264/AAC or compatible muxed audio.

---

## 8. Performance, robustness and testing requirements

### 8.1 Performance

- Traffic vehicles should be kinematic/path followers, not 28 full `VehicleBody3D` simulations.
- Prefer shared materials/meshes where possible; use unique emissive materials only when state animation requires them.
- Keep procedural textures PNG-sized reasonably; target total generated texture memory under ~120 MB uncompressed for Phase 3 additions.
- Avoid per-frame allocations in hot loops. Cache curve length, sampled transforms, sorted lane arrays and obstacle query results.

### 8.2 Robustness

- Guard against missing glTF nodes without crashing; log clear warnings in development.
- Handle corridor ends, red lights, blocked lanes and closed crossings without NaNs, oscillation or vehicles reversing unexpectedly.
- If a route stop is unreachable because the player passes it, keep the marker active; do not silently skip unless the player uses a manual reset.
- All new systems must be optional enough that free roam remains playable even if challenges are inactive.

### 8.3 Automated/manual checks

Minimum checks before acceptance:

1. Godot project loads with zero script parse errors.
2. No runtime errors during 60 seconds of free roam with traffic enabled.
3. `[V]` cycles all six playable vehicles and every bus drives/stops/opens doors.
4. Indicators blink independently on the three new buses and legacy indicators still work.
5. AI traffic stays on correct left-hand side in both directions at multiple corridor points.
6. No AI vehicle intersects the player during normal braking/following.
7. Red lights stop approaching AI vehicles; green releases them.
8. Ja-Ela crossing blocks traffic and train passes visibly.
9. Stop + `O` boarding works for at least one stop on `route_187` and one on `route_240`.
10. HUD updates passenger count, income and next stop without layout overlap.
11. `get_nearby_vehicle_positions()` returns plausible positions for Phase 4 minimap.
12. ffprobe confirms video parameters and all four keyframes exist.

---

## 9. Acceptance criteria

Phase 3 is acceptable only when both implementation and graphics are effectively 10/10:

### Custom buses

- All three custom buses exist at exact paths and are fully playable through `[V]` fleet switching.
- Each is sculpted, multi-part, textured PBR, original and unmistakably inspired by authentic Sri Lankan modified private buses.
- Silver Arrow shows metallic brushed silver + electric-blue arrows/scrollwork/flag badge/trilingual `187 SILVER ARROW LUXURY` board.
- Emerald Express shows neon emerald/lime body + purple/magenta/cyan graphics, pleated curtains, roof speaker/LED accents and `WP ND-8652`.
- Crimson Royal shows crimson/black/gold flames, tiger-stripe/emblem roof treatment, red brow LEDs, gold trim and `SPECIAL` crest.
- Every custom bus has real wheels, glazing, RHD cockpit, seats, doors, lights, license plates and independent `Indicator_Left`/`Indicator_Right` meshes.

### Traffic

- All five AI traffic `.glb` vehicles exist at exact paths and match required dimensions closely.
- None are plain boxes; all have sculpted bodies and correct wheels/lights/details.
- 24–28 vehicles move in both directions on correct left-hand lanes.
- Density is higher near Fort/Pettah.
- Vehicles brake smoothly behind traffic/player, obey red lights and railway barriers, overtake cautiously, edge-hug appropriately and buses pause at stops.
- No clipping, pileups or chaotic lane inversion during normal observation.
- `get_nearby_vehicle_positions()` is available for Phase 4.

### Routes/passengers/challenges

- `route_187`, `route_240`, `sltb_01` and `tuktuk_local` are implemented.
- Active stop shows a glowing 3D pickup zone and animated Sri Lankan waiting passengers.
- Stopping below 4.5 km/h inside the stop zone and opening doors boards/alights passengers.
- Bell plays, realistic LKR fare enters `GameState.money_lkr`, passenger count updates and next stop advances exactly once.
- Time Trial, Smooth Passenger Transport and Precision Bus-Bay Parking are playable with visible objectives/rewards.
- HUD banner is sleek, readable, informative and non-overlapping.

### Evidence/repository hygiene

- `artifacts/phase3_gameplay.mp4` is exactly/about 12 seconds, 1280×720, 30 fps, H.264 with muxed audio.
- Four required keyframe PNGs exist and are crisp.
- Evidence artifacts remain gitignored/uncommitted.
- Only commercially permissive tools/libraries and original procedural artwork are used.
- No Phase 1/2 regression: Colombo–Negombo world, Viking, SLTB bus, tuk-tuk, AudioManager, six cameras and existing HUD/vehicle behavior continue to work.

## 9. User-specified graphics quality bar (added during implementation)

Reference provided by the user: `https://strada-passo-sera.lexn8.chatgpt.site/?utm_source=vibegamer.io&utm_medium=referral` — a realistic 3D driving scene with high-detail vehicle paint/reflections, sculpted body panels, visible mechanical/interior detail, dense vegetation, textured asphalt, atmospheric lighting, shadows and post-processing.

**Minimum interpretation for Phase 3:** visuals must move decisively toward that reference level within the active Godot 4.3 renderer. Do not accept flat low-poly/prototype presentation. Specifically require:

- Glossy/metallic PBR vehicle paint with visible reflections, clearcoat-like highlights, panel seams, rubber seals, grills, lights, mirrors, license plates, wheel rims and tire tread detail.
- Interiors/cockpits visible through glazing, not blacked-out or empty shells; custom buses need curtains/LED/neon details crisp enough to read in screenshots.
- Textured asphalt with lane markings, road-edge wear, junctions, bus bays, railway materials, curbs and grounded props rather than bare flat planes.
- Dense Sri Lankan roadside vegetation/props and atmospheric depth where feasible; scenes should not look empty or sterile.
- Warm sun/ambient lighting, contact shadows, emissive lights/LEDs, fog/atmospheric depth and color-graded contrast suitable for a premium driving game.
- Keyframe screenshots and gameplay video must be framed like a polished driving-game showcase, with close enough camera angles to inspect vehicle detail.

Critics must use this section as a hard graphics-quality bar when scoring. If results look like untextured primitive geometry, flat prototype materials, empty lighting, or low-detail placeholders, graphics must score below 10 and identify concrete fixes.

## 10. Permitted CC0 high-detail vehicle source for graphics iterations

To reach the user's reference-quality bar, the Graphic Designer MAY use verifiable CC0/public-domain GLB base vehicles and then customize them with original Sri Lankan liveries, destination boards, lights, curtains, decorations and proportions. CC0 is commercially permissive and requires no attribution, but preserve license/source notes in `docs/asset_licenses.md`. Do not use CC-BY/non-commercial/copyrighted assets unless the user explicitly supplies them.

Verified CC0 source candidates (tevy.dev, all listed as CC0 1.0):

- High-detail bus base: `https://tevy.dev/models/city-bus/v1/lod0.glb` (34,909 tris; moving `wheel_FL`, `wheel_FR`, `wheel_RL`, `wheel_RR`, `steering_wheel`)
- Sedan / Prius-like traffic base: `https://tevy.dev/models/family-sedan/v1/lod0.glb` (149,996 tris; use LOD1/LOD2 if needed for performance)
- Compact hatchback / Alto-like traffic base: `https://tevy.dev/models/hatchback/v1/lod0.glb` (46,170 tris)
- Hiace/van-like traffic base: `https://tevy.dev/models/family-minivan/v1/lod0.glb` (173,759 tris; use LOD1/LOD2 if needed) or `https://tevy.dev/models/delivery-van/v1/lod0.glb`
- Sri Lankan cargo-lorry-like base: `https://tevy.dev/models/cargo-hauler-van/v1/lod0.glb` or a suitably scaled truck/van model
- Motorcycle base: `https://tevy.dev/models/sport-motorcycle/v1/lod0.glb` (53,948 tris)

Important technical note: these GLBs may use nonstandard multiple binary buffers. If `trimesh` or Godot cannot import them directly, first normalize/repack them to spec-compliant single-buffer GLBs with a permissive tool such as `@gltf-transform/cli` or Blender, then verify in Godot. Rename/retarget moving-part nodes or add compatibility empty nodes as needed (`Wheel_FL` vs `wheel_FL`).

Use these detailed bases where they materially improve realism. The three custom buses still require unmistakable original Sri Lankan modified liveries/decorations; do not leave them as generic teal city buses.

### Escalation after Round 1 inspection

Round 1 still read as stylized/procedural rather than near-reference realism. For subsequent graphics rounds, use of the high-detail CC0 base vehicles is **required where a suitable base exists**, not optional. In particular, the three custom buses must either:

1. use the normalized CC0 city-bus base as their core body/interior and add original Sri Lankan modified-bus livery geometry/materials/decals/LED/cockpit details, or
2. use another equal-or-higher-detail verifiably CC0/user-supplied bus base.

Do not spend another round merely recoloring low-complexity procedural bus shells. Traffic vehicles should likewise use normalized CC0 bases where available, scaled/adjusted to the required proportions and node names.

## 11. Environment realism escalation for remaining rounds

Vehicle quality alone is insufficient: the showcase environment must also stop looking like an empty prototype. For remaining graphics/implementation rounds, prioritize these high-impact fixes before minor decoration:

1. Replace or augment blob bushes/low-poly palm placeholders with detailed CC0 tropical vegetation where performance permits. Verified examples include tevy.dev CC0 `mangrove-tree`, `strangler-fig`, `bird-of-paradise-plant`, and `tree-philodendron`; normalize scale/LOD before use. Keep the existing Colombo–Negombo layout, but cluster vegetation naturally along sidewalks, medians, coastal edges and railway surroundings.
2. Add roadside detail density: wall/fence variation, signposts, poles, wires, small shop props, bus-stop clutter, road debris, curbs, drains, railway ballast and junction clutter. Avoid large empty green/sidewalk planes in showcase frames.
3. Improve asphalt visually with layered procedural albedo/roughness: patched tar strips, tire-polished wheel tracks, edge dust, crack fills, faded paint, oil stains and roughness variation. Keep it subtle and original.
4. Improve lighting/composition within the active renderer: warm directional sun angle, stronger contact shadows, fog/atmospheric depth, controlled exposure, glow for headlights/LEDs, color contrast, and camera angles close enough to show vehicle detail. Avoid blown-out white buildings and flat noon lighting in showcase evidence.
5. Frame evidence intentionally: traffic-drive shot must visibly include several different AI vehicles and a readable traffic light; railway shot must center the crossing, barrier, train and queued traffic; custom-bus shot must show all three buses grounded correctly with no floating/exposed wheels.

These environment/evidence fixes are part of the 10/10 graphics requirement, not optional polish.
