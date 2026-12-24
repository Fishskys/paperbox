import pytest

from app.core.errors import classify_failure
from app.parsing.font_repair import _cmap, _mapping
from app.parsing.text_quality import GarbledTextError, check_text


class Font:
    def __init__(self, widths):
        self.values = {
            'Encoding/Differences': '[2' + ''.join(f'/g{i}' for i in range(36, 52)) + ']',
            'FirstChar': '2',
            'Widths': widths,
        }

    def xref_get_key(self, xref, key):
        return 'array', self.values[key]


def test_only_trusted_glyphs_are_mapped():
    font = Font('[722 667 667 722 611 556 722 722 333 389 722 611 889 722 722 556]')
    mapping = _mapping(font, 1, 'ABCDEF+TimesNewRoman')
    assert mapping == {code: code + 63 for code in range(2, 18)}
    assert not _mapping(font, 1, 'ABCDEF+CambriaMath')
    assert not _mapping(Font('[' + '500 ' * 16 + ']'), 1, 'ABCDEF+TimesNewRoman')
    assert b'<02> <0041>' in _cmap(None, mapping)


def test_identity_cid_requires_matching_widths_and_no_unicode_map():
    from app.parsing.font_repair import _identity_cmap

    font = Font('')
    font.values.update({'DescendantFonts': '[2 0 R]', 'CIDToGIDMap': '/Identity',
                        'W': '[3[250]19 28 500 36[722 667 667 722 611 556 722 722 333 389]]'})
    cmap = _identity_cmap(font, 1, 'ABCDEF+TimesNewRomanPSMT')
    assert b'<0024> <0041>' in cmap and b'<0013> <0030>' in cmap
    font.values['W'] = '[1 30 500]'
    assert not _identity_cmap(font, 1, 'ABCDEF+TimesNewRomanPSMT')
    font.values['W'] = '[3[250]19 28 500 36[722 667 667 722 611 556 722 722 333 389]]'
    font.values['CIDToGIDMap'] = '4 0 R'
    assert not _identity_cmap(font, 1, 'ABCDEF+TimesNewRomanPSMT')


def test_preserve_existing_mapping_and_skip_unknown_cmaps():
    existing = (b'1 begincodespacerange <02> <03> endcodespacerange\n'
                b'1 beginbfchar <02> <03b1> endbfchar\nendcmap')
    result = _cmap(existing, {2: 65, 4: 66})
    assert b'<02> <03b1>' in result and b'<02> <0041>' not in result
    assert b'<04> <0042>' in result
    assert _cmap(result, {4: 66}) is None
    assert _cmap(b'unknown', {4: 66}) is None


def test_text_quality_preserves_equations_and_rejects_dense_noise():
    check_text(('\u65f6\u57df \u03b1 = \u03b2 + \u03c0 \u221e \ufffd\n') * 30, 1)
    for bad in ['\ufffd' * 24, '\x03' * 48, ''.join(map(chr, range(192, 217))) * 5]:
        with pytest.raises(GarbledTextError) as error:
            check_text(bad, 4)
        failure = classify_failure(error.value)
        assert failure.code == 'PARSE_FAILED'
        assert 'page 4' in str(failure)
