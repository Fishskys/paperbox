#!/usr/bin/env bash
# Publish only after GitHub returns the same bytes for every draft asset.
set -euo pipefail
tag=${GITHUB_REF_NAME:?}
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-[a-z]+\.[0-9]+)?$ ]]
cd dist-release
for arch in amd64 arm64; do
  prefix="paperbox-${tag#v}-linux-$arch"
  sha256sum -c "$prefix.sha256"
  for item in online.tar.gz offline.tar.gz images.txt; do test -s "$prefix-$item"; done
done
sha256sum *.tar.gz *-images.txt > SHA256SUMS
flags=()
if [[ $tag == *-* ]]; then flags+=(--prerelease); fi
if gh release view "$tag" >/dev/null 2>&1; then
  [[ $(gh release view "$tag" --json isDraft --jq .isDraft) == true ]] || exit 1
else
  gh release create "$tag" --verify-tag --draft --title "$tag" --notes-file ../release-notes.md "${flags[@]}"
fi
gh release upload "$tag" *.tar.gz *-images.txt SHA256SUMS --clobber
gh release download "$tag" --dir verify
cmp SHA256SUMS verify/SHA256SUMS
(cd verify && sha256sum -c SHA256SUMS)
gh release edit "$tag" --draft=false
