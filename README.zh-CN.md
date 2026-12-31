# GeoRelay

[English](README.md) · 简体中文

GeoRelay 是配合 **TeslaMate 官方镜像** 使用的独立地址适配器。它实现 TeslaMate 使用的 Nominatim 反查与批量查询接口，支持中国大陆使用高德或百度，境外使用 OpenStreetMap。运行时无需 TeslaMate 数据库凭据。

本项目由社区独立维护，与 TeslaMate 官方项目无隶属关系，未获官方背书或支持。

## 快速接入

使用 [TeslaMate 4.6.0](https://github.com/teslamate-org/teslamate/releases/tag/v4.6.0) 或支持 `NOMINATIM_API_HOST` 的兼容版本。选择 [GeoRelay 2.x 适配器](https://github.com/srcheng17/georelay/releases/tag/adapter-v2.0.0)，旧 `latest` 仍供配套镜像使用。

1. 将 [Compose 示例](compose.example.yaml) 合入原有栈，保留其他服务、配置、卷和网络。适配器与 TeslaMate 共享网络，需要外网出口，无需映射主机端口。
2. 按 [.env.example](.env.example) 补充私有环境配置。高德使用 Web 服务 Key，公共 OSM 要求带有真实联系方式的 `NOMINATIM_USER_AGENT`。切换百度时设置 `MAINLAND_PROVIDER=baidu`、`BAIDU_AK` 和 `BAIDU_SK`。密钥支持文件方式。
3. 一次性准备地址库。**已有地址或使用过旧版本**时先按[迁移指南](docs/migration.md)导入。仅从未分配过地址编号的新安装可以直接执行以下命令。

```sh
docker compose run --rm --no-deps georelay-adapter python -m adapter.identity init
docker compose up -d
```

TeslaMate 只需设置 `NOMINATIM_API_HOST=http://georelay-adapter:8080` 并移除旧应用专用变量。请配套备份 PostgreSQL 和适配器的永久地址库。缓存可以重建，丢失永久地址库会导致旧编号无法回查。

## 工作方式

- 保存 WGS84 坐标和稳定的本地编号。仅查询高德大陆接口时临时转为 GCJ-02，百度直接接收 WGS84。底图由 TeslaMate 管理。
- `GET /reverse` 查询单点，`GET /lookup` 每批最多 50 项。历史正数编号直接读取导入的快照，避免误发给 OSM。`GET /health` 检查两个数据库。
- 官方应用可能复用已有地址，切换语言仅更新部分本地化字段，保留地点名、道路、门牌号、邮编和原始数据。
- 仅在可信私网使用。地图服务会收到查询坐标，请遵守服务条款、限流和署名要求。

## 开发与发布

```sh
python3 -m unittest discover -s tests -v
docker build -t georelay-adapter:dev adapter
bash scripts/test_official.sh georelay-adapter:dev
```

CI 在原生 AMD64 和 ARM64 环境运行适配器测试，使用隔离的官方 TeslaMate 和 PostgreSQL 联调。仅推送 `adapter-vX.Y.Z` 标签时向 GHCR 发布通过测试的适配器镜像，镜像版本为 `X.Y.Z`。流程不自动合并、不编译 TeslaMate，也不更新运行中的栈。

[迁移与回滚](docs/migration.md) · [接口与路由](docs/AMAP.md) · [修改记录](adapter/MODIFICATIONS.md) · [AGPL-3.0-or-later](LICENSE) · [声明](NOTICE) · [商标](TRADEMARK.md)
