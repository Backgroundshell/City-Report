"""Bounded validation for user-supplied report fields and raster photographs."""
import base64
import binascii
import io
import re
import warnings

from PIL import Image, UnidentifiedImageError

MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
PHOTO_FORMATS = {'image/jpeg': 'JPEG', 'image/png': 'PNG', 'image/webp': 'WEBP', 'image/gif': 'GIF'}


def text(data, name, label, limit, *, required=True):
    value = data.get(name, '')
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f'{label}: wpisz od {1 if required else 0} do {limit} znaków.')
    return value.strip()


def identifier(value):
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,19}', value):
        value = int(value)
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise ValueError('Wybierz poprawny numer zgłoszenia lub kategorii.')
    return value


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        raise ValueError('Kolor musi mieć format #RRGGBB.')
    return value


def photo(value):
    invalid = 'Wybierz poprawne zdjęcie JPEG, PNG, WebP lub GIF, do 8 MB i 25 megapikseli.'
    if not isinstance(value, str) or len(value) > 4 * ((MAX_PHOTO_BYTES + 2) // 3) + 32:
        raise ValueError(invalid)
    match = re.fullmatch(r'data:(image/(?:jpeg|png|webp|gif));base64,([A-Za-z0-9+/]+={0,2})', value)
    if not match:
        raise ValueError(invalid)
    try:
        raw = base64.b64decode(match[2], validate=True)
        if not raw or len(raw) > MAX_PHOTO_BYTES:
            raise ValueError(invalid)
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=list(PHOTO_FORMATS.values())) as image:
                if image.format != PHOTO_FORMATS[match[1]] or image.width * image.height > MAX_IMAGE_PIXELS:
                    raise ValueError(invalid)
                image.verify()
            with Image.open(io.BytesIO(raw), formats=list(PHOTO_FORMATS.values())) as image:
                image.load()
    except (binascii.Error, OSError, SyntaxError, UnidentifiedImageError,
            Image.DecompressionBombError, Image.DecompressionBombWarning, ValueError) as error:
        raise ValueError(invalid) from error
    return value
