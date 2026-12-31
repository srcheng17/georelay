# GeoRelay 地址适配指南

[中文首页](../README.zh-CN.md) · [Compose](../compose.example.yaml) · [迁移与回滚](migration.md)

## 接入官方 TeslaMate

在 TeslaMate 4.6.0 设置 `NOMINATIM_API_HOST=http://georelay-adapter:8080`。官方客户端和 HTTP 连接池都会使用这个地址。保留现有数据库、MQTT 和其他配置。若有 Nominatim 代理，确保能直连容器网络。只在可信网络内使用，不对公网开放端口。

适配器只接收地址查询，不需要 Tesla 凭据或 PostgreSQL 访问权限。行程与充电关联仍由 TeslaMate 管理。输入和结果保持精确 WGS84，转换只用于相应供应商的请求。官方客户端在保存地址时使用自身的数据库精度。

## 接口

| 请求 | 行为 |
| --- | --- |
| `GET /reverse?format=jsonv2&lat=39.908823&lon=116.397470` | 按规范化坐标查找或分配永久负数 node 编号 |
| `GET /lookup?osm_ids=N-7,W17&format=jsonv2` | 按输入次序还原最多 50 条，历史正数只读本地快照 |
| `GET /health` | 检查永久库和缓存，不查询外部服务 |

兼容官方客户端使用的 Nominatim 子集，支持 `Accept-Language`。高德和百度可能始终返回中文。错误返回非 200 和固定错误类别，避免生成永久 Unknown 地址。缺少历史映射时返回 409，请先核对导入来源。服务保留旧的版本化 POST 接口供显式携带编号和上下文的客户端使用，该接口不修改独立编号库。

地址编号与缓存分离。同一点并发解析在 SQLite 写事务内确认同一编号，网络请求在事务外。缓存过期不会强制 TeslaMate 重写旧地址。语言切换时官方客户端仅更新显示名、城市、区县、邻里、省州、州辖区和国家。道路、门牌、地点名、邮编和原始数据沿用旧值。OSM 来源丢失时停止该批刷新，请核查来源，避免把其他对象当作原地址。

## 路由与名称

`GEOCODER_PROVIDER` 设置默认策略；版本化 POST 请求的 provider 字段可覆盖单次请求。TeslaMate 使用默认配置，地址供应商选择不改变 Web 底图。

| 配置 | 地址服务 |
| --- | --- |
| `GEOCODER_PROVIDER=auto`，`MAINLAND_PROVIDER=amap` | 默认：大陆高德、境外 OSM |
| `GEOCODER_PROVIDER=auto`，`MAINLAND_PROVIDER=baidu` | 大陆百度、境外 OSM |
| `GEOCODER_PROVIDER=amap` / `baidu` / `osm` | 固定使用指定服务 |

自动策略不依赖高德或百度海外权限。常见 GCJ-02 矩形仅用于快速排除，不能当作国界：

1. 框外或已由自动策略确认境外的坐标，直接使用 OSM。
2. 框内先请求选定大陆服务，仅接受明确的大陆地址。
3. 大陆服务失败、缺少凭据或无法确认地区时，由 OSM 确认。只有明确非大陆才接受 OSM；普通 `country_code=cn` 保留大陆服务错误。
4. OSM 港澳结果可能使用 `country_code=cn`，通过 `ISO3166-2-*` 中的 `CN-HK` / `CN-MO` 识别。

显式指定 OSM 的大陆查询不会改变该坐标的自动路由。真实 OSM 对象来源与地区确认分别保存；各策略的文字缓存相互隔离。

固定百度的海外解析需要相应权限。高德通过 `AMAP_API_REGION` 明确选择服务：`mainland` 使用国内接口和 GCJ-02，仅接受明确大陆地址；`global` 使用海外接口和 WGS84，需要对应海外服务 Key。境外固定使用高德时，同时设置 `GEOCODER_PROVIDER=amap`；仅更改 API region 不会改变 auto 的境外 OSM 策略。默认不把国内 Key 自动发送到海外域名。自动策略的境外地址仍使用 OSM，覆盖范围不依赖高德海外权限。

百度 SN 使用对应 AK 的 SK 签名，接口直接接收 WGS84；返回地点、道路和行政区组件。高德浏览器 JSAPI 的 `securityJsCode` 与服务端签名密钥不同，本服务不使用它。

高德使用 `extensions=all`，名称优先级如下：

```text
首条 AOI 名称 → 首条 POI 名称 → 建筑 → 小区 → 道路 → 完整地址
```

仅取供应商排序的首项，不遍历任意周边地点。空数组、缺失名称和错误结构会安全回退，`name` 与 `namedetails.name` 保持一致。已有响应缓存到期后自然刷新，永久身份不变。

公共 Nominatim 请求必须标识调用者并遵守[使用政策](https://operations.osmfoundation.org/policies/nominatim/)。服务使用缓存与本地文件锁串行化请求，每次完成后至少间隔一秒；仅运行一个实例并使用本地持久卷，不用于批量采集。OSM 响应保留数据 attribution。

## 适配器设置

| 变量 | 默认值 / 用途 |
| --- | --- |
| `GEOCODER_PROVIDER` | 默认 `auto`；可选 `auto`、`amap`、`baidu`、`osm` |
| `MAINLAND_PROVIDER` | 默认 `amap`；自动策略大陆服务可选 `amap`、`baidu` |
| `BAIDU_AK` / `BAIDU_AK_FILE` | 百度服务端 AK；同一项两种来源互斥 |
| `BAIDU_SK` / `BAIDU_SK_FILE` | 与 AK 匹配的百度 SN 签名 SK；同一项两种来源互斥 |
| `AMAP_API_REGION` | 默认 `mainland`；`global` 显式选用海外 `sg-restapi.opnavi.com` 接口，请配套该服务的 Key |
| `AMAP_KEY` | 高德 Web 服务 Key，仅提供给 sidecar |
| `AMAP_KEY_FILE` | 可替代 `AMAP_KEY`；两者不能同时设置，文件须让容器 UID 10001 可读 |
| `NOMINATIM_USER_AGENT` | OSM 请求必填，包含应用名和实际联系方式；未配置时 OSM 请求返回 `503` |
| `ADAPTER_IDENTITY_DB` | `/data/identities.sqlite3`，永久编号、来源和历史快照，必须备份 |
| `ADAPTER_CACHE_DB` | `/data/cache.sqlite3`，只保存可丢弃缓存 |
| `CACHE_TTL_SECONDS` | 默认 `86400`，最大 `31536000`；只影响响应缓存 |
| `UPSTREAM_TIMEOUT_SECONDS` | 单次上游默认 `8` 秒，最大 `20`；无自动重试 |
| `LOOKUP_TIMEOUT_SECONDS` | 整批 lookup 默认 `20` 秒，最大 `25` |

显式旧 ADAPTER_DB 或把含 identities 的旧文件指定为新缓存会拒绝启动，旧文件保持不变。新 cache 默认每60秒有界清理最多500条过期记录；TTL 到期不会改写 PostgreSQL。

只需配置实际使用的服务凭据；缺少凭据的查询返回 `503`。所有 `_FILE` 文件需让容器 UID 10001 可读，通过只读挂载或 Compose secrets 提供，不与对应环境变量同时设置。

时间配置必须为大于零的有效数值。reverse 总预算为 `min(25, 2 × UPSTREAM_TIMEOUT_SECONDS + 1)` 秒，默认 17 秒，包含必要的地区确认；lookup 共享整批预算。单次上游响应读取上限为 1 MiB。

## 来源与许可

官方 [TeslaMate](https://github.com/teslamate-org/teslamate) 的 [LICENSE](../LICENSE)、[NOTICE](../NOTICE)、[TRADEMARK.md](../TRADEMARK.md) 原样保留；代码按 AGPL-3.0-or-later 提供，修改说明见 [MODIFICATIONS.md](../MODIFICATIONS.md)。适配器镜像保留自身代码许可与修改说明。

[高德逆地理编码文档](https://lbs.amap.com/api/webservice/guide/api/georegeo)、[百度逆地理编码文档](https://lbs.baidu.com/faq/api?title=webapi/guide/webservice-geocoding-abroad-base)、[Nominatim 使用政策](https://operations.osmfoundation.org/policies/nominatim/)与 [OpenStreetMap 数据许可](https://www.openstreetmap.org/copyright)分别约束对应服务和数据。
