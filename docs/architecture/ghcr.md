# GHCR 镜像发布

[镜像工作流](../../.github/workflows/images.yml) 复用 [Verify](../../.github/workflows/verify.yml)，要求后端、前端、契约、迁移及 [版本检查](../../scripts/check_release.py) 通过。维护者以 `deploy/VERSION` 对齐 Python、npm、锁文件、Compose、文档和变更记录后推送对应 `v*` 标签，不要提前公开 Release。手动运行只检查、构建、打包和验收离线安装，不发布。

原生 AMD64 与 ARM64 runner 分别构建。单平台推送 API 和 WebUI，AMD64 标签为版本号，ARM64 加 `-arm64` 后缀。新包按主机架构选择；`latest` 保留 AMD64。离线验收使用独立 runner，限制 Docker 守护进程联网并使用内部容器网络。先空配置启动，再用独立测试提供商验证 PDF 导入、关键词检索、下载哈希和重启持久化。验收脚本只能用于一次性 GitHub 托管环境。

离线验收通过后从同一归档加载镜像推送，在线验收在独立 runner 匿名安装并核对清单摘要。AMD64 另从最新正式版在线包导入样本，升级、回滚后分别检查版本、检索和原件。新增版本对要先评估数据库与卷兼容性，明确加入 `paperbox` 的升级白名单；不支持的迁移阻止发布。

通过后对安装包和镜像摘要清单生成 GitHub 构建证明，可用 `gh attestation verify 文件名 --repo Fishskys/paperbox` 验证。发布脚本上传四个安装包、两份镜像摘要和 `SHA256SUMS` 到草稿，回读校验后公开。失败可重试草稿，不覆盖已公开版本。镜像写入和 Release 不是原子操作；失败时先检查已上传的版本镜像和草稿，不直接移动 Git 标签。

[latest 工作流](../../.github/workflows/latest.yml) 在正式 Release 发布或标签镜像构建验收成功后核对 GitHub 最新正式版。只有匹配的 `v主版本.次版本.修订号` 才会进入验收，预发布版不更新 `latest`。两张版本镜像均通过匿名拉取和容器检查后，按摘要添加 `latest` 并再次匿名核对。若 Release 先于镜像发布，镜像工作流成功后会再次触发；也可手动运行该工作流同步当前正式版。安装和升级仍使用固定版本。
