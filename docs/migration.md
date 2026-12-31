# Migration and recovery · 迁移与回滚

[English overview](../README.md) · [中文首页](../README.zh-CN.md) · [配置](AMAP.md)

The export is read-only and contains private location data. Pipe it directly to the importer. It supports the paired PostgreSQL identity schema and unmodified databases with positive IDs. Do not use it for an older SQLite-only deployment with unmigrated negative IDs. Preserve the original inputs until both backup and restore have been verified.

## 1. Prepare · 准备

- Back up the original configuration, secrets, exact image digests, volumes and a PostgreSQL custom dump. Restore and test on an isolated network without vehicle credentials. Never start two loggers against the same vehicle.
- 选择没有行程和充电的时间。先在副本验证，再停止地址写入方并重新备份。保留旧适配器卷，给新服务使用**独立空卷**。使用 bind mount 时让 UID 10001 独占读写。不得删除旧库或通过重新初始化解决缺失编号。
- Merge [the Compose fragment](../compose.example.yaml) in a staged copy. Keep DB credentials, MQTT, port bindings and all other services. Remove `GEORELAY_ADDRESS_MODE`, `NOMINATIM_BASE_URL` and `NOMINATIM_LOCAL_IDENTITIES_ONLY` from TeslaMate. Set `NOMINATIM_API_HOST=http://georelay-adapter:8080`. Keep the official app and the adapter on the same private network.
- The examples assume service names `database`, `teslamate`, `georelay-adapter`, and the PostgreSQL image's standard environment. Run from the Compose directory, with `export_addresses.sql` from this release. Keep shell tracing off.

## 2. Transfer · 一次性迁移

Stop the existing app first. Take a verified cutover backup before applying the staged Compose changes. Do not run `init` before import. The destination must not exist.

```bash
set -euo pipefail
docker compose stop teslamate
# Take the final database backup here, then activate the staged Compose file.
docker compose pull teslamate georelay-adapter
docker compose exec -T database sh -ec \
  'psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  < scripts/export_addresses.sql |
  docker compose run --rm --no-deps -T georelay-adapter python -m adapter.identity import
docker compose run --rm --no-deps -T georelay-adapter python -m adapter.identity audit
```

The importer validates the sequence reservation, IDs, coordinates, provenance and row count. It creates a complete new SQLite database atomically. An invalid or truncated stream stops the import. It refuses to replace an existing file. The JSON input limit is 128 MiB.

核对导入数量和 PostgreSQL 的正负编号统计。未知地址 `unknown/0` 不计入导入。原始坐标与编号保留，重复精确坐标、来源冲突、超过已分配范围的编号都会阻止导入。旧正数编号可能来自历史系统，仅保留对应显示字段快照，不请求同编号的公开 OSM 对象。原地址主键、行程和充电外键不需修改。

## 3. Switch and verify · 切换验证

```sh
docker compose up -d --no-deps --wait georelay-adapter
docker compose up -d --no-deps --wait teslamate
docker compose exec -T georelay-adapter python -m adapter.identity audit
```

Verify actual version, address lookup by old and new IDs, login state, MQTT, fresh telemetry and dependent clients. The old sequence, precision and partial index can stay in place. Do not reduce coordinate precision or delete migration history. After cutover the legacy sequence is **not** the allocation authority. Do not run the initial export again to recreate lost state.

## 4. Backup and rollback · 配套备份

Back up PostgreSQL and the persistent registry at a consistent, quiescent point. Keep both private. Copy backups off the volume and verify a restore. The adapter cache is disposable. Use a new destination each time.

```sh
docker compose exec -T georelay-adapter python -m adapter.identity backup /data/registry-backup.sqlite3
```

回滚时先停止新应用与适配器，保存新的 PostgreSQL 和编号库。只在隔离库验证恢复后切回同一截止点的旧数据库、旧配置、精确镜像和旧卷。新产生的行程、充电事件和编号需要另行保留和核对。仅更换镜像可能造成旧序列复用新编号。不要覆盖唯一一份生产库或将恢复演练副本接入车辆。
