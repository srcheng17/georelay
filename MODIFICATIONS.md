# GeoRelay source and changes / 来源与修改

GeoRelay now ships a standalone geocoding adapter. Run it with an unmodified upstream TeslaMate image. This project is an unofficial community tool and is not affiliated with, endorsed by, or supported by the official TeslaMate project.

旧版 GeoRelay 曾分发修改过的 TeslaMate。保留原有 LICENSE、NOTICE 和 TRADEMARK.md。旧版源码可按其镜像 revision 从 Git 历史获取。独立适配器的修改记录见 [adapter/MODIFICATIONS.md](adapter/MODIFICATIONS.md)。

- 2026-12-31: Retired the patched application build. The adapter implements the Nominatim calls used by official TeslaMate and imports the paired deployment's address identities.

## Earlier paired versions

Modification dates / 修改日期：

- 2026-10-02: Added the independent AMap/OSM geocoding adapter and configurable `NOMINATIM_BASE_URL` with shared Geocoder/Finch validation; added AMap place-name selection and configurable AMap/Baidu/OSM providers.
- 2026-10-03: Explicit address refresh also updates place name, road, house number and raw address fields while preserving identity and coordinates. `NOMINATIM_LOCAL_IDENTITIES_ONLY=true` skips historical positive identities during refresh; the default `false` retains the upstream reverse fallback. Local lookup refreshes mainland batches with bounded concurrency.
- 2026-10-03: Restricted upstream integration to the address URL and refresh patches. Removed the GeoRelay UI, translation and icon modifications and the upstream legal/visual snapshot gates. The application keeps TeslaMate branding and its original legal files and Dockerfile; GeoRelay remains the repository, image and independent adapter name. Exact source pinning, strict address patch application and address/build tests remain in place.

- 2026-10-03: Moved permanent local address identities, exact WGS84 coordinates and verified provider provenance into TeslaMate/PostgreSQL. Added versioned requests, disposable adapter caches, explicit fresh/legacy initialization and audited import. Historical IDs and drive/charge associations are preserved; image-only downgrade is insufficient after new IDs are allocated.
- 2026-10-03: Added exact-source GitHub Release records for verified image pairs, upstream version change notes and release-only repair, with isolated trusted-main writing and completion gates.

Corresponding Source: https://github.com/srcheng17/georelay. The image's `org.opencontainers.image.revision` identifies the exact commit: open `https://github.com/srcheng17/georelay/tree/<revision>`. For historical paired images, the corresponding commit includes `upstream.json`, `patches/` and the build scripts. Standalone images use the `adapter/` directory. The `org.opencontainers.image.source` label links to the source repository.

向其他使用者提供修改版本时，同时提供该版本对应源码的访问方式。公开镜像同时提供对应源码 commit；构建与发布不执行生产部署。
