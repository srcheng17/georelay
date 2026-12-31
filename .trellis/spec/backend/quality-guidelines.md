# 验证与发布

- 执行 `python3 -m unittest discover -s tests -v` 和 `git diff --check`。更改协议、迁移或构建流程时覆盖失败路径与隐私边界。
- `docker build -t georelay-adapter:dev adapter` 后运行 `bash scripts/test_official.sh georelay-adapter:dev`。使用隔离网络、临时数据、模拟供应商和未修改的官方镜像。
- PR 只检查。原生 AMD64 和 ARM64 检查通过后，显式版本标签任务只发布已验证的适配器镜像。不要改动旧版 latest。分别核验 GitHub 检查、匿名拉取与实际部署。
- 中英文 README 保持一致，保留上游许可与修改记录。生产备份、令牌、密钥、日志和地址数据不得提交到仓库。
