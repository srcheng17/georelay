-- Run with psql -XqAt -v ON_ERROR_STOP=1 after stopping address writers.
-- Stream stdout directly into "python -m adapter.identity import".
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '60s';
SET LOCAL lock_timeout = '5s';
SELECT to_regclass('public.georelay_address_identity_seq') IS NOT NULL AS paired \gset
\if :paired
SELECT greatest(legacy_high_water, -last_value - CASE WHEN is_called THEN 0 ELSE 1 END) AS reserved
FROM georelay_identity_state CROSS JOIN georelay_address_identity_seq
WHERE singleton AND version = 1 AND legacy_high_water >= 0 \gset
\else
-- Unmodified installations may have historical positive addresses only.
\set reserved 0
\endif
SELECT json_build_object(
  'version', 1, 'reserved', :reserved, 'count', count(*),
  'rows', coalesce(json_agg(json_build_object(
    'osm_type', osm_type, 'osm_id', osm_id,
    'lat', latitude::text, 'lon', longitude::text,
    'data', CASE WHEN osm_id < 0 THEN
        json_build_object('metadata', raw->'georelay', 'osm_id', raw->'osm_id',
                          'osm_type', raw->'osm_type', 'lat', raw->>'lat', 'lon', raw->>'lon')
      ELSE json_build_object('display_name', display_name, 'name', name,
        'address', json_build_object('city', city, 'country', country, 'county', county,
          'neighbourhood', neighbourhood, 'state', state, 'state_district', state_district,
          'road', road, 'house_number', house_number, 'postcode', postcode))
      END
  ) ORDER BY id), '[]'::json)
) FROM addresses WHERE NOT (osm_type IS NOT DISTINCT FROM 'unknown' AND osm_id IS NOT DISTINCT FROM 0);
COMMIT;
