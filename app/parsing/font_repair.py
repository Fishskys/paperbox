"""Recover missing ASCII mappings for width-verified subset fonts."""

import re


def _reference(name):
    import pymupdf

    family = name.split('+')[-1].replace(' ', '')
    if not re.fullmatch(r'(TimesNewRoman|Arial)(PS)?[-,]?(Bold)?(Italic)?(MT)?', family):
        return None
    key = 'ti' if family.startswith('Times') else 'he'
    style = ('b' if 'Bold' in family else '') + ('i' if 'Italic' in family else '')
    suffix = {'b': 'bo', 'i': 'it', 'bi': 'bi', '': 'ro' if key == 'ti' else 'lv'}
    return pymupdf.Font(key + suffix[style])


def _mapping(doc, xref, name):
    reference = _reference(name)
    if reference is None:
        return {}
    diff = doc.xref_get_key(xref, 'Encoding/Differences')[1]
    widths = doc.xref_get_key(xref, 'Widths')[1]
    first = doc.xref_get_key(xref, 'FirstChar')[1]
    if not first.isdigit() or not widths.startswith('[') or '/g' not in diff:
        return {}
    widths = widths[1:-1].split()
    candidates = {}
    tested = 0
    code = 256
    for token in re.findall(r'/[^/\s\]]+|\d+', diff):
        if token.isdigit():
            code = int(token)
            continue
        # In these subsets g3 is space, g36 is A. Never extrapolate to math.
        if re.fullmatch(r'/g\d{1,2}', token) and 3 <= int(token[2:]) <= 97:
            char = int(token[2:]) + 29
            tested += 1
            i = code - int(first)
            if code > 255 or not 0 <= i < len(widths) or not widths[i].isdigit():
                return {}
            if abs(int(widths[i]) - reference.glyph_advance(char) * 1000) <= 3:
                candidates[code] = char
        code += 1
    if len(set(candidates.values())) < 16 or len(candidates) < tested * .9:
        return {}
    return candidates


def _identity_cmap(doc, xref, name):
    reference = _reference(name)
    if reference is None:
        return None
    child = re.fullmatch(r'\[\s*(\d{1,9}) 0 R\s*\]', doc.xref_get_key(xref, 'DescendantFonts')[1])
    if not child:
        return None
    ref = int(child[1])
    if doc.xref_get_key(ref, 'CIDToGIDMap')[1] != '/Identity':
        return None
    widths = doc.xref_get_key(ref, 'W')[1]
    if not widths.startswith('['):
        return None
    # CID widths are either start [w ...] or start end w. Bound expansion to ASCII.
    values = {}
    for match in re.finditer(r'(\d{1,5})\s*(?:\[([\d\s]+)\]|\s+(\d{1,5})\s+(\d{1,5}))', widths):
        start = int(match[1])
        if match[2]:
            for cid, width in enumerate(match[2].split(), start):
                if 3 <= cid <= 97 and len(width) <= 5:
                    values[cid] = int(width)
        else:
            for cid in range(max(3, start), min(97, int(match[3])) + 1):
                values[cid] = int(match[4])
    mapping = {cid: cid + 29 for cid, width in values.items()
               if abs(width - reference.glyph_advance(cid + 29) * 1000) <= 3}
    if len(mapping) < 16 or len(mapping) < len(values) * .9 or 3 not in mapping:
        return None
    return _cmap(None, mapping, wide=True)


def _cmap(existing, mapping, *, wide=False):
    if existing:
        # Extend only simple one-byte maps; leave unknown CMap syntax untouched.
        if (existing.count(b'endcmap') != 1 or b'usecmap' in existing
                or existing.count(b'begincodespacerange') != 1):
            return None
        match = re.search(rb'1\s+begincodespacerange\s*<([\da-fA-F]{2})>\s*<([\da-fA-F]{2})>\s*endcodespacerange', existing)
        if not match:
            return None
        low, high = (int(n, 16) for n in match.groups())
        mapping = {k: v for k, v in mapping.items() if not low <= k <= high}
        existing = existing[:match.start()] + b'1 begincodespacerange <00> <ff> endcodespacerange' + existing[match.end():]
    else:
        existing = (b'/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n'
                    b'/CMapName /PaperboxASCII def /CMapType 2 def\n'
                    b'1 begincodespacerange <00> <ff> endcodespacerange\n'
                    b'endcmap CMapName currentdict /CMap defineresource pop end end')
    if not mapping:
        return None
    if wide:
        existing = existing.replace(b'<00> <ff>', b'<0000> <ffff>')
    digits = 4 if wide else 2
    rows = [f'<{code:0{digits}x}> <{char:04x}>' for code, char in mapping.items()]
    block = f'{len(rows)} beginbfchar\n' + '\n'.join(rows) + '\nendbfchar\n'
    return existing.replace(b'endcmap', block.encode() + b'endcmap')


def repair(document):
    changed = False
    seen = set()
    for page in document:
        for xref, _, kind, name, _, encoding, *_ in page.get_fonts():
            if not xref or xref in seen or kind not in ('Type1', 'Type0') or '+' not in name:
                continue
            seen.add(xref)
            typ, value = document.xref_get_key(xref, 'ToUnicode')
            if kind == 'Type0' and encoding == 'Identity-H' and typ == 'null':
                cmap = _identity_cmap(document, xref, name)
            elif kind == 'Type1' and typ in ('null', 'xref'):
                mapping = _mapping(document, xref, name)
                if not mapping:
                    continue
                existing = document.xref_stream(int(value.split()[0])) if typ == 'xref' else None
                cmap = _cmap(existing, mapping)
            else:
                continue
            if cmap:
                ref = document.get_new_xref()
                document.update_object(ref, '<<>>')
                document.update_stream(ref, cmap)
                document.xref_set_key(xref, 'ToUnicode', f'{ref} 0 R')
                changed = True
    return document.tobytes() if changed else b''
