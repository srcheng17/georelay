#!/usr/bin/env bash
# No external requests, credentials, host ports or persistent volumes.
set -euo pipefail
image=${1:?pass the adapter image}
app=teslamate/teslamate:4.6.0@sha256:30d781392e3633f01ef3071fbf1bc771233f69c185abdbe9f45e453992d74c61
db=postgres:18-trixie
name="georelay-test-$$-$RANDOM"
cleanup() {
  docker rm -fv "$name-app" "$name-adapter" "$name-db" >/dev/null 2>&1 || true
  docker network rm "$name" >/dev/null
}
docker network create --internal "$name" >/dev/null
trap cleanup EXIT
docker run --detach --name "$name-db" --network "$name" --network-alias db \
  --tmpfs /var/lib/postgresql --env POSTGRES_PASSWORD=fixture --env POSTGRES_DB=fixture "$db" >/dev/null
docker run --detach --name "$name-adapter" --network "$name" --network-alias georelay-adapter \
  --tmpfs /data:uid=10001,gid=10001,mode=0700 --read-only --env AMAP_KEY=fixture \
  "$image" sh -ec 'python -m adapter.identity init && exec python -c "$1"' _ '
from adapter import server
def fixture(provider, *args):
    assert provider == "amap"
    return {"status":"1","regeocode":{"formatted_address":"Test Place",
            "addressComponent":{"province":"北京市","country":"中国"},"aois":[{"name":"Test POI"}]}}
server.upstream = fixture
server.main()
' >/dev/null
docker run --detach --name "$name-app" --network "$name" --network-alias app \
  --env DATABASE_HOST=db --env DATABASE_USER=postgres --env DATABASE_NAME=fixture \
  --env DATABASE_PASS=fixture --env ENCRYPTION_KEY=isolated-fixture-only --env DISABLE_MQTT=true \
  --env HTTP_BINDING_ADDRESS=0.0.0.0 --env NOMINATIM_API_HOST=http://georelay-adapter:8080 "$app" >/dev/null
docker exec -i "$name-adapter" python - <<'PY'
import time, urllib.request
for _ in range(90):
    try:
        with urllib.request.urlopen("http://app:4000/sign_in", timeout=2) as r:
            assert r.status == 200
        break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit("Official image failed to start")
PY
docker exec "$name-app" bin/teslamate rpc '
alias TeslaMate.Locations
alias TeslaMate.Locations.Geocoder
point = %{latitude: Decimal.new("39.908823"), longitude: Decimal.new("116.39747")}
{:ok, first} = Locations.find_address(point)
true = first.osm_type == "node" and first.osm_id < 0 and first.name == "Test POI"
{:ok, same} = Locations.find_address(point)
true = first.id == same.id
{:ok, [details]} = Geocoder.details([first], "zh-CN")
true = details.osm_id == first.osm_id
{:ok, [{_, _}]} = Locations.fetch_localized_addresses("en")
IO.puts("Official TeslaMate reverse, repeat, lookup and language refresh passed")
'
