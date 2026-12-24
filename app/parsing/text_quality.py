"""Reject dense decoding failures, not isolated math or multilingual text."""

import re

from app.parsing.pdf import PdfParseError


class GarbledTextError(PdfParseError):
    """Readable PDF with an unusable text layer."""


_BAD = re.compile(r'[\ufffd\x00-\x08\x0b\x0e-\x1f\x7f-\x9f]')
_SCRAMBLED = re.compile(r'[\u00c0-\u00ff\u2020\u2021\u2022\u221e]')


def _broken(text: str) -> bool:
    bad = len(_BAD.findall(text))
    if bad >= 8 and bad * 5 >= len(text):
        return True
    # MuPDF can substitute mixed Latin-1 letters and punctuation instead of U+FFFD.
    if len(text) >= 80 and len(_SCRAMBLED.findall(text)) * 2 >= len(text):
        return len(set(_SCRAMBLED.findall(text))) >= 12 and not re.search(r'[a-zA-Z]{4}', text)
    return False


def check_text(text: str, page: int) -> None:
    if _broken(text) or any(_broken(line) for line in text.splitlines() if len(line) >= 32):
        raise GarbledTextError(f'garbled PDF text on page {page}: unreliable character mapping')


def check_pages(markdown, spans):
    if not spans:
        check_text(markdown, 1)
    for span in spans:
        check_text(markdown[span.char_start:span.char_end], span.page)
