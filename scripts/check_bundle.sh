#!/usr/bin/env bash
# Only run on a disposable Linux Actions runner, against a fresh archive.
set -euo pipefail
[[ ${RUNNER_ENVIRONMENT:-} == github-hosted && $GITHUB_ACTIONS == true ]]
archive=$(realpath "$1")
target=${2:+$(realpath "$2")}
work=$(mktemp -d)
cd "$work"
tar xzf "$archive" --strip-components=1
version=$(<deploy/VERSION)
[[ ! -e deploy/.state && ! -e deploy/.env ]]
sudo sysctl -w vm.max_map_count=262144
if [[ -f deploy/images.tar ]]; then
  # Keep container DNS and service-to-service traffic but deny registry access.
  printf '\nnetworks:\n  default:\n    internal: true\n' >> deploy/compose.yaml
  sudo systemctl set-property --runtime docker.service IPAddressDeny=any IPAddressAllow=localhost
fi
./paperbox init </dev/null
project=$(head -1 deploy/.state/identity)
dc() { docker compose -p "$project" -f deploy/compose.yaml "$@"; }
export PB_DB_PASSWORD=$(sed -n '2p' deploy/.state/identity)
cleanup() {
  if [[ $1 != 0 ]]; then dc logs --tail 40; fi
  docker rm -f probe >/dev/null 2>&1 || true
  dc down -v
}
trap 'cleanup $?' EXIT
./paperbox start
./paperbox doctor
# Exercise ingestion with an isolated provider, never a project default.
dc exec -T api .venv/bin/python -c 'import httpx; assert not httpx.get("http://webui/health").json()["degraded"]'
dc down -v
rm deploy/.state/installed
printf '\nHEALTH_PROBE_CACHE_TTL=2\nEMBEDDING_URL=http://probe:9000\nEMBEDDING_MODEL=probe\nEMBEDDING_DIMENSION=8\n' >> deploy/advanced.env
dc up -d postgres opensearch
docker run -d --rm --network "${project}_default" --name probe "localhost/paperbox/api:$version" .venv/bin/python -c '
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
class Probe(BaseHTTPRequestHandler):
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        data = [{"index":i, "embedding":[0.5]*8} for i in range(len(req["input"]))]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"model":"probe", "data":data}).encode())
HTTPServer(("",9000),Probe).serve_forever()'
./paperbox start
dc exec -T api .venv/bin/python - <<'PY'
import pymupdf, httpx
doc = pymupdf.open()
for _ in range(3):
    page = doc.new_page()
    page.insert_text((50, 60), 'Releaseprobe document verification', fontsize=18)
    page.insert_text((50, 100), 'Releaseprobe tests persistence of scientific literature.\n' * 25)
data = doc.tobytes()
with httpx.Client(base_url='http://webui', timeout=30) as client:
    assert '<html' in client.get('/').raise_for_status().text
    print(client.post('/api/papers/ingest/files', files={'files': ('probe.pdf',data,'application/pdf')}).raise_for_status().json())
print('PDF ready', len(data))
import hashlib
open('/srv/data/storage/probe.sha256', 'w').write(hashlib.sha256(data).hexdigest())
PY
verify() {
  dc exec -T api .venv/bin/python - "$1" <<'PY'
import hashlib, sys, time, httpx
with httpx.Client(base_url='http://webui', timeout=20) as client:
    for _ in range(45):
        health = client.get('/health').raise_for_status().json()
        if not health['degraded']:
            break
        time.sleep(2)
    assert health['version'] == sys.argv[1] and not health['degraded'], health
    for _ in range(60):
        hits = client.post('/api/search', json={'query':'releaseprobe','mode':'keyword'}).raise_for_status().json()['results']
        if hits:
            break
        time.sleep(2)
    assert hits, client.get('/api/jobs').text[:1000]
    data = client.get('/api/papers/' + hits[0]['paper_id'] + '/file').raise_for_status().content
    assert hashlib.sha256(data).hexdigest() == open('/srv/data/storage/probe.sha256').read()
    print('Verified version, keyword search and PDF digest:', sys.argv[1])
PY
}
verify "$version"
if [[ -n $target ]]; then
  tar xzf "$target" --strip-components=1
  next=$(<deploy/VERSION)
  [[ $next != "$version" ]]
  ./paperbox upgrade --dry-run
  ./paperbox upgrade --apply
  verify "$next"
  ./paperbox rollback --apply
  verify "$version"
  exit 0
fi
dc up -d --force-recreate --no-deps api webui
./paperbox restart
verify "$version"
