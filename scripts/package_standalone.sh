#!/usr/bin/env bash
# Assemble a platform-specific release directory from prebuilt local images.
set -euo pipefail
out=${1:?usage: package_standalone.sh NEW_DIRECTORY}
mkdir "$out"
out=$(cd "$out" && pwd)
cd "$(dirname "$0")/.."
mkdir "$out/deploy"
cp paperbox README.md UserManual.md UPGRADING.md LICENSE "$out/"
cp deploy/{.env.example,advanced.env.example,compose.yaml,onnx.yaml,bootstrap.py,validate.py,VERSION} "$out/deploy/"
cd "$out/deploy"
if [[ ${2:-} == --online ]]; then exit 0; fi
uname -m > platform
version=$(<VERSION)
images=(localhost/paperbox/api:"$version" localhost/paperbox/webui:"$version"
        docker.io/library/postgres:15.2-alpine
        docker.io/opensearchproject/opensearch:3.6.0 quay.io/minio/minio:RELEASE.2025-04-22T22-12-26Z)
if command -v docker >/dev/null; then
  docker save -o images.tar "${images[@]}"
else
  podman save --multi-image-archive -o images.tar "${images[@]}"
fi
sha256sum images.tar > images.sha256
