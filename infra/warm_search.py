"""Keep the active Lucene segments warm without pinning pages or writing data."""

import ctypes
import json
import mmap
import os
from pathlib import Path
import re
import time
from urllib.parse import quote
from urllib.request import urlopen


MIB = 1024 * 1024
ROOT = Path('/usr/share/opensearch/data/nodes/0/indices')


def active_uuid(alias):
    path = quote(alias, safe='')
    url = f'http://127.0.0.1:9200/{path}/_settings?filter_path=*.settings.index.uuid'
    with urlopen(url, timeout=5) as response:
        settings, = json.load(response).values()
    uuid = settings['settings']['index']['uuid']
    if not re.fullmatch(r'[A-Za-z0-9_-]+', uuid):
        raise ValueError('invalid index UUID')
    return uuid


def residency(file, length):
    # A private mapping lets ctypes obtain the address without faulting in data.
    pages = (length + mmap.PAGESIZE - 1) // mmap.PAGESIZE
    flags = bytearray(pages)
    with mmap.mmap(file.fileno(), length, access=mmap.ACCESS_COPY) as view:
        address = ctypes.addressof(ctypes.c_char.from_buffer(view))
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.mincore(ctypes.c_void_p(address), ctypes.c_size_t(length),
                        (ctypes.c_ubyte * pages).from_buffer(flags)):
            raise OSError(ctypes.get_errno(), 'mincore')
    return flags


def warm(directory, budget):
    checked = read = 0
    # Compound segments also contain vector data. Keep selection stable when
    # the corpus outgrows the budget instead of cycling through the whole index.
    files = directory.glob('[0-9]*/index/_*')
    for path in sorted(files, key=lambda p: (p.suffix not in {'.vec', '.vex', '.cfs'}, p)):
        if checked >= budget:
            break
        if path.is_symlink() or not path.is_file():
            continue
        try:
            with path.open('rb', buffering=0) as file:
                size = min(os.fstat(file.fileno()).st_size, budget - checked)
                if not size:
                    continue
                checked += size
                flags = residency(file, size)
                for start in range(0, size, MIB):
                    end = min(start + MIB, size)
                    pages = flags[start // mmap.PAGESIZE:(end + mmap.PAGESIZE - 1) // mmap.PAGESIZE]
                    if 0 in pages:
                        file.seek(start)
                        read += len(file.read(end - start))
        except FileNotFoundError:
            continue  # A merge removed the segment.
    return {'checked_bytes': checked, 'read_bytes': read}


def main():
    alias = os.getenv('OPENSEARCH_ALIAS', 'paper_chunks_current')
    budget = int(os.getenv('OPENSEARCH_WARM_MIB', '1024')) * MIB
    interval = int(os.getenv('OPENSEARCH_WARM_SECONDS', '300'))
    previous = None
    while budget > 0:
        start = time.monotonic()
        try:
            uuid = active_uuid(alias)
            metrics = warm(ROOT / uuid, budget)
            if not metrics['checked_bytes']:
                raise ValueError('no local segments found')
            if previous != uuid or metrics['read_bytes']:
                print(json.dumps(dict(event='index_warm', uuid=uuid, **metrics,
                                      seconds=round(time.monotonic() - start, 3))), flush=True)
            previous = uuid
        except (OSError, ValueError, KeyError) as exc:
            if interval <= 0:
                raise
            if previous is not False:
                print(json.dumps(dict(event='index_warm_unavailable', error=str(exc))), flush=True)
            previous = False
        if interval <= 0:
            return
        time.sleep(interval if previous else min(15, interval))


if __name__ == '__main__':
    main()
