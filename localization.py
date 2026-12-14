"""Shared, plain-text localization and additive language/domain migrations."""
from functools import lru_cache
import json
from math import isfinite
from pathlib import Path
import re

LOCALES = {'pl': 'pl-PL', 'en': 'en-GB', 'uk': 'uk-UA'}
ROOT = Path(__file__).resolve().parent
CATALOG_DIR = ROOT / 'static/locales' if (ROOT / 'static/locales').is_dir() else ROOT / 'locales'
STATUS_LABELS = {'new': 'Nowe', 'in_progress': 'W toku', 'resolved': 'Rozwiązane', 'rejected': 'Odrzucone'}
CATEGORY_LABELS = {
    'roads': 'Droga', 'lighting': 'Oświetlenie', 'cleaning': 'Czystość', 'greenery': 'Zieleń',
    'pavement': 'Chodnik', 'traffic': 'Oznakowanie i sygnalizacja', 'parking': 'Parkowanie',
    'transport': 'Transport publiczny', 'cycling': 'Infrastruktura rowerowa',
    'furniture': 'Mała architektura', 'playgrounds': 'Place zabaw i rekreacja', 'other': 'Inne',
}


def locale(value, *, strict=False):
    if isinstance(value, str) and value in LOCALES:
        return value
    if strict:
        raise ValueError('Unsupported language.')
    return 'pl'


@lru_cache(maxsize=3)
def catalog(language):
    return json.loads((CATALOG_DIR / (locale(language) + '.json')).read_text(encoding='utf-8'))


def validate_catalogs():
    catalogs = {language: catalog(language) for language in LOCALES}
    baseline = catalogs['pl']
    for language, data in catalogs.items():
        if set(data) != set(baseline):
            raise ValueError('Translation catalog keys differ: ' + language)
        for key, value in data.items():
            if not isinstance(value, type(baseline[key])):
                raise ValueError('Translation value types differ: ' + key)
            values = value.values() if isinstance(value, dict) else (value,)
            if isinstance(value, dict) and set(value) != {'one', 'few', 'many', 'other'}:
                raise ValueError('Incomplete plural forms: ' + key)
            if not all(isinstance(item, str) and item for item in values):
                raise ValueError('Empty or invalid translation: ' + key)
            expected = set(re.findall(r'\{(\w+)\}', next(iter(baseline[key].values())) if isinstance(baseline[key], dict) else baseline[key]))
            if any(set(re.findall(r'\{(\w+)\}', item)) != expected for item in values):
                raise ValueError('Translation placeholders differ: ' + key)
    return True


def plural(language, count):
    if isinstance(count, bool) or not isinstance(count, (int, float)) or (isinstance(count, float) and not isfinite(count)):
        raise ValueError('Plural count must be finite.')
    number = abs(count)
    if number != int(number):
        return 'other'
    number = int(number)
    language = locale(language)
    if language == 'en':
        return 'one' if number == 1 else 'other'
    if number == 1 or (language == 'uk' and number % 10 == 1 and number % 100 != 11):
        return 'one'
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return 'few'
    return 'many'


def translate(key, language='pl', params=None, *, count=None):
    language = locale(language)
    selected = catalog(language)
    used_language = language if key in selected else 'pl'
    value = selected.get(key, catalog('pl').get(key, key))
    if isinstance(value, dict):
        value = value[plural(used_language, count)]
    arguments = dict(params or {})
    if count is not None:
        arguments['count'] = count
    for name, argument in arguments.items():
        value = value.replace('{' + name + '}', str(argument))
    return value


def status_code(value):
    if not isinstance(value, str):
        return None
    if value in STATUS_LABELS:
        return value
    return next((code for code, label in STATUS_LABELS.items() if label == value), None)


def status_label(value, language='pl'):
    code = status_code(value)
    return translate('status.' + code, language) if code else value


def category_label(category, language='pl'):
    item = dict(category)
    key = item.get('translation_key')
    # A renamed built-in becomes user-authored text and keeps its exact label.
    if key in CATEGORY_LABELS and item.get('name') == CATEGORY_LABELS[key]:
        return translate('category.' + key, language)
    return item.get('name', '')


def reconcile(account_language, account_explicit, guest_language, guest_explicit):
    if account_explicit:
        return locale(account_language), False
    if guest_explicit:
        return locale(guest_language), True
    return locale(account_language), False


def migrate(connection):
    """Expand without rewriting legacy status/category text or user content."""
    postgres = getattr(connection, 'dialect', 'sqlite') == 'postgresql'
    generated = 'STORED' if postgres else 'VIRTUAL'
    for table, additions in {
        'users': {
            'locale': "TEXT NOT NULL DEFAULT 'pl' CHECK(locale IN ('pl','en','uk'))",
            'locale_explicit': 'INTEGER NOT NULL DEFAULT 0 CHECK(locale_explicit IN (0,1))',
        },
        'categories': {'translation_key': 'TEXT'},
        'reports': {'status_code': 'TEXT GENERATED ALWAYS AS (' + _status_expression() + ') ' + generated},
    }.items():
        pragma = 'table_xinfo' if table == 'reports' and not postgres else 'table_info'
        columns = {row[1] for row in connection.execute('PRAGMA ' + pragma + '(' + table + ')')}
        for name, definition in additions.items():
            if name not in columns:
                connection.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')
    connection.execute('CREATE INDEX IF NOT EXISTS reports_status_codes ON reports(status_code)')
    fill_domain_codes(connection)


def fill_domain_codes(connection):
    """Assign built-in category keys after fresh startup seeding."""
    columns = {row[1] for row in connection.execute('PRAGMA table_info(categories)')}
    if 'color' not in columns:
        return
    for key, label in CATEGORY_LABELS.items():
        # Without historical origin flags, a custom-colored legacy label is
        # deliberately left custom rather than guessed to be system-authored.
        connection.execute('UPDATE categories SET translation_key=? WHERE name=? AND lower(color)=? AND translation_key IS NULL',
                           (key, label, _category_colors()[key]))


def _category_colors():
    return {'roads':'#2f80ed','lighting':'#f2b84b','cleaning':'#34b27b','greenery':'#8c6ee7',
            'pavement':'#38bdf8','traffic':'#dc6b32','parking':'#64748b','transport':'#0891b2',
            'cycling':'#0d9488','furniture':'#b7791f','playgrounds':'#db6b97','other':'#78716c'}


def _status_expression():
    # Generated codes also follow writes from a compatible older application.
    # Never rewrite the legacy field: unknown user/legacy text remains intact.
    return """CASE status WHEN 'Nowe' THEN 'new' WHEN 'W toku' THEN 'in_progress'
        WHEN 'Rozwiązane' THEN 'resolved' WHEN 'Odrzucone' THEN 'rejected'
        WHEN 'new' THEN 'new' WHEN 'in_progress' THEN 'in_progress'
        WHEN 'resolved' THEN 'resolved' WHEN 'rejected' THEN 'rejected' ELSE NULL END"""
