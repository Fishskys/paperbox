# GHCR 镜像发布

[镜像工作流](../../.github/workflows/images.yml) 在推送 `v*` 标签时核对 `deploy/VERSION`，按 `linux/amd64` 单平台推送 API 和 WebUI。版本标签指向平台镜像本身，不包含多平台索引和附加构建证明。手动运行只构建和打包。

发布验收在独立的未登录 runner 上运行：匿名拉取两个版本标签，逐一比对推送时的清单摘要，检查 API 导入与版本、WebUI 的 Nginx 配置。两个包都须允许公开拉取。单独存在无标签的镜像摘要不算发布成功。
