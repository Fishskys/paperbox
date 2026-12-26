#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(<deploy/VERSION)
engine=docker
if ! command -v docker >/dev/null; then engine=podman; fi
for service in api webui; do
  context=.
  [[ $service == api ]] || context=frontend
  "$engine" build -t "localhost/paperbox/$service:$version" "$context"
done
"$engine" run --rm --network none "localhost/paperbox/api:$version" .venv/bin/python -c 'import app.main, app, sys; assert app.__version__ == sys.argv[1]' "$version"
