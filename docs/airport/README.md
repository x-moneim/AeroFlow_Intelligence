# AeroFlow Airport Assets V2

Original, fictional academic vector map. Not a real airport or navigation chart. No external assets or dependencies.

- `airport.svg`: full world, clean base map. ViewBox `0 0 6000 3600`.
- `airport_closeup.svg`: same world, cropped to airport viewBox `2100 1180 1800 1200`.
- `airport_paths.svg` / `airport_paths_closeup.svg`: colored path overlays.
- `airport_layout.json`, `paths.json`: shared coordinate system and route templates.
- `preview.html`: offline browser preview, with Play/Pause, gate selection, speed, seek, Radar/Airport zoom and path visibility. Eight-second demo stop at gate, followed by an instantaneous 180-degree heading change. One aircraft only, not a live simulator.
- `generate_airport.py`, `build_preview.py`: standard-library Python generators. Run both (in that order) to rebuild.

## Geometry contract

Schema version 2.0 supersedes version 1.0. Ten logical paths, sixteen directional geometries. P01/P02 = independent arrival/departure runways and air corridors, P03/P04 = taxiways, P05–P10 = six gate paths, each with `arrival` and `departure` variants. The two variants share a single gate entrance stem, turning into/out of a common one-way apron lane. Resolve route segments using `(path_id, variant)` and inclusive `from_index`/`to_index`; all route coordinates are world coordinates. The `svg_d_local` geometry requires the `airport_offset` transform. ViewBox changes only camera, never simulation coordinates. Map units have no physical conversion. `phase_markers` indicate fictional air/ground transitions.

All twelve connected arrival/departure templates and maximum waypoint spacing (7 map units + rounding tolerance) are validated by the generator. Interpolate along distance, not directly between arbitrary updates across a corner. Use actual route indices or intermediate geometry for smooth frontend animation. At the gate, keep position fixed during turnaround; flip heading at departure. The 8 seconds is only preview time, not the actual modeled turnaround interval.

## Simulation scope

Reserve gates exclusively; keep the reservation while the aircraft is parked and until it clears the gate. Arrival/departure taxiways share an apron spine, so the two runways alone do not establish collision freedom. For the first fictional simulator, serialize ground movements and reserve shared apron resources before movement, with independently scheduled air corridors. This preview does not implement multi-aircraft resource allocation, backend/API integration, event publication or a production simulator. No real-world airport geometry or safety criteria are implied.
