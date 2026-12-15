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


# Legacy exceptions are mapped only at the API boundary, never in stored content.
API_MESSAGE_KEYS = {'Attachment exceeds the file limit.': 'attachments.large',
 'Attachment is unavailable.': 'attachments.failed',
 'Attachment not found.': 'resident.resource_not_found',
 'Attachment quota is full. Existing files are preserved.': 'attachments.quota',
 'Attachment staging expired.': 'attachments.failed',
 'Attachments exceed the message limit.': 'attachments.large',
 'Brak uprawnień do historii zgłoszenia.': 'validation.history_access',
 'Choose up to ten distinct attachments.': 'validation.attachments',
 'Disk reserve reached; upload cancelled.': 'attachments.quota',
 'Hasło musi mieć 8–128 znaków oraz zawierać małą i wielką literę, cyfrę i znak specjalny (np. %, @ lub !).': 'resident.use_8_128_characters_an_uppercase_and_lowercase_letter_a_number_and_a_special_charact_516a80',
 'Hasło musi mieć 8–128 znaków, małą i wielką literę, cyfrę oraz znak specjalny (np. %, @ lub !).': 'resident.use_8_128_characters_an_uppercase_and_lowercase_letter_a_number_and_a_special_charact',
 'Hasło musi spełniać wszystkie poniższe wymagania.': 'resident.your_password_must_meet_every_requirement_below',
 'Imię i nazwisko': 'resident.full_name',
 'Imię i nazwisko musi mieć od 1 do 100 znaków.': 'resident.full_name_must_contain_1_100_characters',
 'Insufficient reserved disk space for this upload.': 'attachments.quota',
 'Invalid unread filter.': 'validation.filter',
 'Jeśli rejestracja była możliwa, konto zostało utworzone. Możesz się zalogować. Jeśli masz już konto, użyj dotychczasowego hasła.': 'resident.registration_confirmation',
 'Message not found.': 'resident.report_not_found',
 'Nazwa kategorii': 'validation.category_name',
 'Nazwa zdjęcia': 'validation.photo_name',
 'Nie masz jeszcze konta?': 'resident.new_to_cityreport',
 'Nie masz jeszcze zgłoszeń.': 'resident.you_have_no_reports_yet',
 'Nie można połączyć się z aplikacją.': 'resident.cannot_connect_to_the_application',
 'Nie można połączyć się z aplikacją. Spróbuj ponownie.': 'resident.cannot_connect_to_the_application_try_again',
 'Nie można połączyć się z serwerem. Spróbuj ponownie.': 'resident.cannot_connect_to_the_server_try_again',
 'Nie udało się pobrać adresu': 'resident.could_not_find_the_address',
 'Nie udało się pobrać adresu. Możesz wysłać zgłoszenie z zaznaczonym punktem.': 'resident.could_not_find_the_address_you_can_submit_the_selected_point',
 'Nie udało się pobrać sugestii AI. Spróbuj ponownie.': 'resident.could_not_get_an_ai_suggestion_try_again',
 'Nie udało się przeanalizować zdjęcia.': 'resident.could_not_analyse_the_photo',
 'Nie udało się ustalić lokalizacji.': 'resident.could_not_find_your_location',
 'Nie udało się utworzyć konta. Spróbuj ponownie.': 'resident.could_not_create_an_account_try_again',
 'Nie udało się wczytać historii zgłoszenia. Spróbuj ponownie.': 'resident.could_not_load_report_history_try_again',
 'Nie udało się wczytać mapy. Możesz wyszukać adres lub użyć GPS.': 'resident.map_unavailable_search_for_an_address_or_use_gps',
 'Nie udało się wczytać zdjęcia.': 'resident.could_not_load_the_photo',
 'Nie udało się wczytać zgłoszenia.': 'resident.could_not_load_this_report',
 'Nie udało się wczytać zgłoszeń': 'resident.could_not_load_reports',
 'Nie udało się wczytać zgłoszeń. Spróbuj ponownie.': 'resident.could_not_load_reports_try_again',
 'Nie udało się wykonać operacji. Spróbuj ponownie.': 'resident.could_not_complete_the_action_try_again',
 'Nie udało się wylogować. Spróbuj ponownie.': 'resident.could_not_sign_out_try_again',
 'Nie udało się wyszukać adresu. Spróbuj ponownie, wskaż punkt na mapie lub użyj GPS.': 'resident.could_not_search_for_an_address_try_again_select_a_map_point_or_use_gps',
 'Nie udało się wysłać zgłoszenia. Spróbuj ponownie.': 'resident.could_not_submit_the_report_try_again',
 'Nie udało się wyświetlić zdjęcia.': 'resident.could_not_display_the_photo',
 'Nie udało się zalogować. Spróbuj ponownie.': 'resident.could_not_sign_in_try_again',
 'Nie udało się zapisać danych. Sprawdź dane i spróbuj ponownie.': 'resident.could_not_save_your_data_check_it_and_try_again',
 'Nie udało się zapisać zgłoszenia.': 'resident.could_not_save_the_report',
 'Nie znaleziono adresu. Dopisz miejscowość lub wskaż punkt na mapie.': 'resident.address_not_found_add_the_town_or_select_a_point_on_the_map',
 'Nie znaleziono zasobu': 'resident.resource_not_found',
 'Nie znaleziono zasobu.': 'resident.resource_not_found_a6fa01',
 'Nie znaleziono zgłoszenia.': 'resident.report_not_found',
 'Nie znaleziono zgłoszeń.': 'resident.no_reports_found',
 'Nieprawidłowa długość żądania.': 'validation.body_length',
 'Nieprawidłowa strona zgłoszeń.': 'validation.page',
 'Nieprawidłowe dane': 'resident.invalid_data',
 'Nieprawidłowe parametry listy zgłoszeń.': 'validation.query',
 'Nieprawidłowe położenie punktu na mapie.': 'validation.coordinates',
 'Nieprawidłowe źródło opisu.': 'resident.invalid_description_source',
 'Nieprawidłowy adres e-mail lub hasło': 'resident.invalid_email_address_or_password',
 'Nieprawidłowy filtr lub sortowanie zgłoszeń.': 'validation.filter',
 'Nieprawidłowy kursor historii.': 'validation.history_cursor',
 'Podaj imię i nazwisko, adres e-mail oraz hasło.': 'resident.enter_your_full_name_email_and_password',
 'Podaj poprawny adres e-mail.': 'resident.enter_a_valid_email_address',
 'Przekaż identyfikator UUID request_id, zachowywany przy ponowieniu.': 'validation.message_uuid',
 'Ten identyfikator ponowienia dotyczy innej wiadomości.': 'validation.message_retry',
 'The upload reservation expired. Please retry.': 'attachments.failed',
 'Tytuł': 'validation.title',
 'Wpisz adres o długości do 250 znaków.': 'validation.address',
 'Wpisz opis problemu albo dodaj zdjęcie, aby Gemini przygotował sugestię': 'resident.describe_the_problem_or_add_a_photo_for_a_gemini_suggestion',
 'Wpisz swoje hasło': 'resident.enter_your_password',
 'Wpisz wiadomość od 1 do 4000 znaków.': 'validation.message_length',
 'Wybierz adres z listy.': 'resident.choose_an_address_from_the_list',
 'Wybierz adres z wyszukiwarki, wskaż punkt na mapie lub użyj GPS.': 'resident.choose_a_search_result_select_a_map_point_or_use_gps',
 'Wybierz do dziesięciu różnych załączników.': 'validation.attachments',
 'Wybierz istniejącą kategorię.': 'validation.category',
 'Wybierz limit od 1 do 100 wpisów.': 'validation.history_limit',
 'Wybierz poprawne zdjęcie JPEG, PNG, WebP lub GIF, do 8 MB i 25 megapikseli.': 'resident.choose_a_valid_jpeg_png_webp_or_gif_up_to_8_mb_and_25_megapixels',
 'Wybierz poprawny numer zgłoszenia lub kategorii.': 'resident.choose_a_valid_report_or_category_number',
 'Wybierz poprawny rodzaj wiadomości.': 'validation.message_type',
 'Wybierz zdjęcie JPEG, PNG, WebP lub GIF, do 8 MB.': 'resident.choose_jpeg_png_webp_or_gif_up_to_8_mb',
 'Wymagany format JSON': 'resident.json_format_required',
 'Wyszukiwanie adresów jest chwilowo niedostępne.': 'validation.location_unavailable',
 'Zaloguj się, aby kontynuować': 'resident.sign_in_to_continue',
 'Zbyt wiele żądań. Spróbuj ponownie później.': 'resident.too_many_requests_try_again_later',
 'Żądanie musi pochodzić z tej samej witryny.': 'resident.the_request_must_come_from_this_site',
 'Żądanie przekracza dozwolony rozmiar 12 MB.': 'validation.body_large'}


def api_message(message, language='pl', *, error=True, private=False):
    """Return a stable key, localized text and interpolation parameters."""
    key = API_MESSAGE_KEYS.get(message)
    params = {}
    if key is None:
        match = re.fullmatch(r'(Tytuł|Adres|Opis|Nazwa zdjęcia|Nazwa kategorii): wpisz od (0|1) do ([0-9]+) znaków\.', message)
        if match:
            fields = {'Tytuł':'validation.title','Adres':'resident.address','Opis':'resident.description',
                      'Nazwa zdjęcia':'validation.photo_name','Nazwa kategorii':'validation.category_name'}
            key = 'validation.text_length'
            params = {'field':translate(fields[match[1]],language),'min':int(match[2]),'max':int(match[3])}
    if key is None and error:
        if private: key = 'photo.unavailable'
        elif locale(language) != 'pl': key = 'resident.could_not_complete_the_action_try_again'
    return (key, translate(key,language,params) if key else message, params)
