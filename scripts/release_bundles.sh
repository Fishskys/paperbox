#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(<deploy/VERSION)
case $(uname -m) in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; *) exit 1 ;; esac
prefix=paperbox-$version-linux-$arch
mkdir dist-release
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for mode in online offline; do
  args=()
  if [[ $mode == online ]]; then args+=(--online); fi
  bash scripts/package_standalone.sh "$work/$mode" "${args[@]}"
  file="dist-release/$prefix-$mode.tar.gz"
  tar -C "$work" -czf "$file" "$mode"
  [[ $(stat -c %s "$file") -lt 2147483648 ]] || { echo "$file exceeds release asset limit" >&2; exit 1; }
done
cd dist-release
sha256sum *.tar.gz > "$prefix.sha256"
