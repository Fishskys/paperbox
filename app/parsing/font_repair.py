"""Recover missing ASCII mappings for a narrow family of subset Type1 fonts."""

import re


def _mapping(doc, xref, name):
    import pymupdf

    family = name.split('+')[-1]
    if not re.fullmatch(r'(TimesNewRoman|Arial)(PS)?[-,]?(Bold)?(Italic)?(MT)?', family):
        return {}
    key = 'ti' if family.startswith('Times') else 'he'
    style = ('b' if 'Bold' in family else '') + ('i' if 'Italic' in family else '')
    suffix = {'b': 'bo', 'i': 'it', 'bi': 'bi', '': 'ro' if key == 'ti' else 'lv'}
    reference = pymupdf.Font(key + suffix[style])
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


def _cmap(existing, mapping):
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
    rows = [f'<{code:02x}> <{char:04x}>' for code, char in mapping.items()]
    block = f'{len(rows)} beginbfchar\n' + '\n'.join(rows) + '\nendbfchar\n'
    return existing.replace(b'endcmap', block.encode() + b'endcmap')


def repair(document):
    changed = False
    seen = set()
    for page in document:
        for xref, _, kind, name, *_ in page.get_fonts():
            if not xref or xref in seen or kind != 'Type1' or '+' not in name:
                continue
            seen.add(xref)
            mapping = _mapping(document, xref, name)
            if not mapping:
                continue
            typ, value = document.xref_get_key(xref, 'ToUnicode')
            if typ not in ('null', 'xref'):
                continue
            existing = document.xref_stream(int(value.split()[0])) if typ == 'xref' else None
            cmap = _cmap(existing, mapping)
            if cmap:
                ref = document.get_new_xref()
                document.update_object(ref, '<<>>')
                document.update_stream(ref, cmap)
                document.xref_set_key(xref, 'ToUnicode', f'{ref} 0 R')
                changed = True
    return document.tobytes() if changed else b''
