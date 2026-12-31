# GeoRelay

English · [简体中文](README.zh-CN.md)

GeoRelay is a standalone geocoder for the **official TeslaMate image**. It implements the Nominatim requests TeslaMate uses to resolve a point and refresh a group of addresses. Use AMap or Baidu in mainland China, with OpenStreetMap elsewhere. No patched TeslaMate build or runtime database password is required.

This project is an unofficial community tool and is not affiliated with, endorsed by, or supported by the official TeslaMate project.

## Start here

Use [TeslaMate 4.6.0](https://github.com/teslamate-org/teslamate/releases/tag/v4.6.0) or a compatible version with `NOMINATIM_API_HOST`. Use a **2.x** [GeoRelay adapter release](https://github.com/srcheng17/georelay/releases/tag/adapter-v2.0.0). The old `latest` tag belongs to the paired application.

1. Merge [compose.example.yaml](compose.example.yaml) into the existing stack. Keep the other services, networks, volumes and settings. Connect the adapter to TeslaMate's network with outbound access, without publishing its port.
2. Merge [.env.example](.env.example) into your private environment. Configure a Web Service key for AMap and an identifying `NOMINATIM_USER_AGENT` with a real contact for public OSM. For Baidu, set `MAINLAND_PROVIDER=baidu`, `BAIDU_AK` and `BAIDU_SK`. Key files are supported.
3. Set up the registry once. **Existing addresses or an older deployment** require the [migration procedure](docs/migration.md) before startup. Only a genuinely new installation with no previous IDs should run the following commands.

```sh
docker compose run --rm --no-deps georelay-adapter python -m adapter.identity init
docker compose up -d
```

The TeslaMate setting is `NOMINATIM_API_HOST=http://georelay-adapter:8080`. Remove the former GeoRelay application settings. Back up the identity volume together with PostgreSQL. Deleting the cache is safe. Losing the registry breaks existing ID lookups.

## Behavior

- The adapter keeps WGS84 coordinates and stable local IDs. Mainland AMap requests use GCJ-02 in transit. Baidu accepts WGS84. TeslaMate's map tiles are unchanged.
- `GET /reverse` resolves one point. `GET /lookup` accepts up to 50 IDs. Historical positive IDs are served from imported snapshots, never assumed to be public OSM IDs. `GET /health` checks both databases.
- TeslaMate controls persistence. Its language refresh updates selected localized fields. Repeated points can reuse the stored address. Names, roads, house numbers, postcodes and raw data are not rewritten by the official language refresh.
- Keep this service private. Provider terms, rate limits and attribution requirements apply. Queries sent to providers include location information.

## Development and releases

```sh
python3 -m unittest discover -s tests -v
docker build -t georelay-adapter:dev adapter
bash scripts/test_official.sh georelay-adapter:dev
```

CI tests the image on native AMD64 and ARM64 with an isolated official TeslaMate and PostgreSQL. Only an explicit `adapter-vX.Y.Z` tag publishes the tested adapter images to GHCR as `X.Y.Z`. The workflow does not merge PRs, rebuild TeslaMate or deploy to running stacks.

[Migration and recovery](docs/migration.md) · [Configuration and routing (Chinese)](docs/AMAP.md) · [Changes](adapter/MODIFICATIONS.md) · [AGPL-3.0-or-later](LICENSE) · [Notice](NOTICE) · [Trademark](TRADEMARK.md)
