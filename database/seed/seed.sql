\set ON_ERROR_STOP on
-- Exact V2 JSON is read from the read-only seed mount during first database initialization.
INSERT INTO operational.airport (airport_id,layout,timezone,weather_latitude,weather_longitude)
SELECT body->>'airport_id',body,'Africa/Casablanca',35.594444,-5.320000
FROM (SELECT pg_read_file('/seed/airport_layout.json')::jsonb AS body) source
ON CONFLICT (airport_id) DO UPDATE SET layout=EXCLUDED.layout,timezone=EXCLUDED.timezone,
  weather_latitude=EXCLUDED.weather_latitude,weather_longitude=EXCLUDED.weather_longitude;

INSERT INTO operational.gates (gate_id,airport_id,definition)
SELECT gate->>'gate_id',layout->>'airport_id',gate
FROM operational.airport CROSS JOIN LATERAL jsonb_array_elements(layout->'gates') gate
ON CONFLICT (gate_id) DO UPDATE SET definition=EXCLUDED.definition,airport_id=EXCLUDED.airport_id;

INSERT INTO operational.paths (path_id,variant,definition)
SELECT path->>'path_id',path->>'variant',path
FROM jsonb_array_elements((pg_read_file('/seed/paths.json')::jsonb)->'paths') path
ON CONFLICT (path_id,variant) DO UPDATE SET definition=EXCLUDED.definition;

INSERT INTO operational.airlines (airline_id,name,code,country)
SELECT airline->>'airline_id',airline->>'name',airline->>'code',airline->>'country'
FROM jsonb_array_elements(pg_read_file('/seed/airlines.json')::jsonb) airline
ON CONFLICT (airline_id) DO UPDATE SET name=EXCLUDED.name,code=EXCLUDED.code,country=EXCLUDED.country;

-- Deliberately academic thresholds; they are not aviation operating limits.
INSERT INTO operational.weather_rules (rule_id,weather_parameter,operator,threshold,severity,direction,is_active) VALUES
  ('WX-WIND-WARN','wind_speed_kmh','GTE',45,'WARNING','BOTH',true),
  ('WX-WIND-HOLD','wind_speed_kmh','GTE',65,'CRITICAL','BOTH',true),
  ('WX-VIS-ARR','visibility_km','LT',2,'CRITICAL','ARRIVAL',true),
  ('WX-RAIN-WARN','precipitation_mm','GTE',10,'WARNING','BOTH',true)
ON CONFLICT (rule_id) DO UPDATE SET weather_parameter=EXCLUDED.weather_parameter,operator=EXCLUDED.operator,
  threshold=EXCLUDED.threshold,severity=EXCLUDED.severity,direction=EXCLUDED.direction,is_active=EXCLUDED.is_active;

INSERT INTO analytics.dim_airline (airline_id,name,code)
SELECT airline_id,name,code FROM operational.airlines
ON CONFLICT (airline_id) DO UPDATE SET name=EXCLUDED.name,code=EXCLUDED.code;
INSERT INTO analytics.dim_gate (gate_id)
SELECT gate_id FROM operational.gates ON CONFLICT DO NOTHING;
