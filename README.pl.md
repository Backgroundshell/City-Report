# CityReport

Zdjęcia nowych zgłoszeń i dowody w odpowiedziach administratora/mieszkańca mają
oddzielne akcje aparatu i galerii. Aparat prosi o tylną kamerę dopiero po kliknięciu;
obsługuje podgląd, ponowienie, zatwierdzenie i anulowanie. Brak sprzętu lub zgody
pozostawia działającą galerię. Przesłanie następuje dopiero po zatwierdzeniu i przez
zwykły formularz. Zdjęcia są zapisywane jako JPEG z poprawną orientacją, bez EXIF,
do 8 MiB/25 megapikseli, zgodnie z obiema ścieżkami. Strumienie i lokalne adresy
są zwalniane przy podglądzie, anulowaniu, zamknięciu i nawigacji. Aparat wymaga HTTPS
lub localhost. Testy automatyczne używają syntetycznych strumieni; aparaty Android
Chrome/iOS Safari, obrót i uprawnienia wymagają jeszcze sprawdzenia na urządzeniach.

**Moje zgłoszenia** pokazują łączną liczbę nieprzeczytanych wiadomości
administratora, a nie liczbę zgłoszeń. Filtr **Nieprzeczytane** zachowuje stan
`#/my-reports?unread=1`. Widoczna karta mieszkańca z dostępem do sieci pobiera
małe podsumowanie `/api/resident/unread` co 60 sekund: najwyżej jedno żądanie
naraz, z timeoutem dziesięciu sekund. Zmiana odświeża bieżące karty lub pulpit
bez pobierania rozmów. Potwierdzenie odczytu odświeża licznik od razu; ukryte
karty i tryb offline wstrzymują odpytywanie. Po błędach odstęp rośnie do pięciu
minut. Wylogowanie i opuszczenie strony usuwają timery i żądania. Odpytywanie
nie oznacza wiadomości jako przeczytanych. Każda aktywna widoczna karta ma osobny budżet.

**Pulpit** mieszkańca to niezależny widok `#/home`. Pięć klikalnych statystyk
otwiera odpowiedni filtr **Moich zgłoszeń**: wszystkie, nowe, w toku, rozwiązane
i odrzucone. Pulpit pokazuje do sześciu ostatnich zgłoszeń, ośmiu aktywności
rozmowy/statusu i sześciu podsumowań nieprzeczytanych odpowiedzi, z linkami do
autoryzowanej historii. `GET /api/resident/dashboard` zwraca wyłącznie statystyki
zalogowanego mieszkańca i ograniczone podsumowania, bez treści wiadomości, zdjęć,
priorytetów administratora i globalnego dziennika. Odświeżanie, linki bezpośrednie
i historia przeglądarki zachowują niezależność pulpitu i listy. Obsługa odczytu,
błędów i ręczne odświeżenie są dostępne w pl/en/uk.

Karty zgłoszeń mieszkańca pokazują trwałą liczbę nieprzeczytanych wiadomości
administratora i wskaźnik załączników. Link historii otwiera od razu rozmowę.
Potwierdzane są tylko wiadomości administratora faktycznie widoczne w obszarze
ekranu po poprawnym odczycie; lista, ukryta karta, błędy i przerwana nawigacja nie
potwierdzają niewidzianych wpisów. Zapisywane są dokładne numery wyświetlonych
wiadomości, więc nowe równoczesne odpowiedzi i kolejne strony pozostają nieprzeczytane.
Własne odpowiedzi nie zwiększają licznika. `POST /api/reports/{id}/read` przyjmuje
do 100 różnych `event_ids` i korzysta wyłącznie z zalogowanego właściciela.
Odświeżenie drugiego urządzenia pobiera ten sam zapisany stan. Migracja 7 dodaje
indeksowane potwierdzenia bez zmiany treści; czytnik schematu 6 pozostaje zgodny.

Odpowiedzi administratora i mieszkańca mają wspólny wybór wielu plików z kontrolą
rozmiaru/liczby, nazwami, postępem, anulowaniem, usuwaniem i ponawianiem.
Wysłanie najpierw przesyła pliki kolejno, potem zapisuje wiadomość atomowo.
Błąd zachowuje tekst, wybrane pliki i potwierdzone identyfikatory tymczasowe
w pamięci otwartej strony; odświeżenie lub wylogowanie wymaga ponownego wyboru.
Obrazy i obsługiwane filmy mają jawnie uruchamiane podglądy; dokumenty i brak
kodeka korzystają z autoryzowanego pobierania. Filmy używają `preload=none`.
Lokalne adresy obiektów i multimedia są zwalniane przy zmianie podglądu lub
nawigacji. Usunięcie przesłanego pliku anuluje staging; przerwane i porzucone
pliki usuwa istniejące sprzątanie. Kontrolki korzystają z katalogów pl/en/uk.
Przed wysłaniem dowodów wymagana jest treść wiadomości.

Załączniki wiadomości korzystają z etapowego przesyłania binarnego:
`POST /api/reports/{id}/attachments` z właściwym `Content-Type`, nazwą
zakodowaną procentowo w `X-Filename` i dokładnym `Content-Length`.
Zwrócone identyfikatory przekaż w tablicy `attachments` wiadomości. Tylko
wysyłający może powiązać pliki ze swoją wiadomością; zapis jest atomowy ze
statusem, historią i dziennikiem. Właściciel zgłoszenia i administrator pobierają
powiązane pliki przez `GET`/`HEAD /api/attachments/{id}`, także pojedynczy zakres
bajtów. `POST /api/attachments/{id}/cancel` anuluje własny plik tymczasowy.
Niepowiązanych plików nie można pobrać; usuwa je istniejące ograniczone sprzątanie.

Limity oznaczają bajty dziesiętne: 10 000 000/obraz, 20 000 000/dokument,
100 000 000/film, 150 000 000/wiadomość, maksymalnie dziesięć plików.
Zmienne backendu `CITYREPORT_ATTACHMENT_IMAGE_BYTES`, `DOCUMENT_BYTES`,
`VIDEO_BYTES`, `MESSAGE_BYTES` (ten sam prefiks) przyjmują dodatnie wartości
do 150 000 000; proxy nadal ogranicza pojedynczy upload do 100 000 000 bajtów.
Ogólny limit JSON pozostaje 12 MiB. JPEG/PNG/WebP to sprawdzane nieruchome obrazy
do 25 megapikseli; dokumenty: PDF, TXT UTF-8 i ograniczony DOCX bez makr;
filmy: MP4, MOV, WebM, sprawdzane przez FFmpeg/ffprobe. Docker zawiera narzędzie;
instalacja natywna wymaga go w PATH. Linux ogranicza pamięć, CPU i deskryptory
procesu sprawdzającego, wyłącza protokoły sieciowe i stosuje timeout dziesięciu
sekund. Pobieranie używa disposition attachment i nosniff; walidacja nie jest
antywirusem. Dotychczasowe zdjęcia zgłoszeń zachowują limity i oryginalne bajty.
Kontrolki wyboru wielu plików są osobną kolejną funkcją.

**Language / Język:** [English](README.md) | [Polski](README.pl.md)

Zgłoszenie #13 dodaje trwałe limity żądań i ograniczenia zasobów. Domyślne wartości na stałe okno 60 sekund wynoszą 30 logowań, 10 rejestracji, 40 żądań AI, 20 przesyłanych zdjęć, 120 pozostałych zapisów i 300 odczytów API. Uwierzytelnianie jest ograniczane według adresu klienta oraz znormalizowanego konta; zapis, AI i przesyłanie zdjęć mają dodatkowe limity użytkownika wspólne dla sesji i urządzeń. Automatyczny opis zdjęcia korzysta ze wspólnego limitu AI. HTTP 429 zawiera `Retry-After`; odrzucone żądania nie wywołują Gemini ani kolejnego haszowania hasła.

Dodatnie limity ustawiają `CITYREPORT_RATE_LOGIN`, `CITYREPORT_RATE_REGISTER`, `CITYREPORT_RATE_AI`, `CITYREPORT_RATE_UPLOAD`, `CITYREPORT_RATE_WRITE`, `CITYREPORT_RATE_READ` i `CITYREPORT_RATE_WINDOW` (sekundy, domyślnie 60). Lokalny i produkcyjny Compose przekazują ustawienia z pliku środowiska; `.env.production.example` zawiera wartości domyślne. Liczniki są trwałe w PostgreSQL/SQLite, mają limit 10 000 kluczy i ograniczone usuwanie wygasłych wpisów. Dzierżawy w bazie dopuszczają dwa jednoczesne wywołania Gemini i dwie walidacje obrazu; `CITYREPORT_AI_CONCURRENCY` zmienia limit Gemini. Dzierżawa wygasa po 240 sekundach po awarii procesu; żądanie dostawcy nadal ma limit 180 sekund, a odpowiedź najwyżej 2 MiB. `CITYREPORT_HTTP_THREADS` ogranicza wątki żądań (domyślnie 16, zakres 2–64); nadmiarowe połączenia otrzymują HTTP 503 z `Retry-After: 1`. Limit bezczynności połączenia wynosi 30 sekund.

Przekazane adresy klienta są ignorowane, jeśli bezpośredni nadawca nie należy do jawnej listy CIDR `CITYREPORT_TRUSTED_PROXIES`. Ustawiaj wyłącznie sprawdzone sieci reverse proxy. Używany jest pierwszy niezaufany adres od prawej strony `X-Forwarded-For`, co zapobiega podszywaniu się przez dopisanie adresu z lewej. Bez konfiguracji zaufanego proxy klienci za nim współdzielą limit adresu; limity użytkownika i konta nadal działają. Sesje, zgłoszenia i zdjęcia są zachowane. Testy syntetyczne: `python -m unittest discover -s tests -p test_rate_limits.py -v`; cały zestaw: `python -m unittest discover -s tests -v`. Wspólne dane testowe czyszczą liczniki między niezależnymi przypadkami, natomiast testy limitów sprawdzają rzeczywiste ograniczenia.

CityReport to platforma internetowa do zgłaszania problemów w przestrzeni miejskiej: dziur, niedziałających latarni, uszkodzonych chodników, przepełnionych koszy i innych usterek. Mieszkańcy podają lokalizację i mogą dołączyć zdjęcie. Administratorzy zarządzają naprawami, priorytetami i korespondencją ze służbami oraz korzystają z asystenta Gemini. Ekrany mieszkańca, administratora i uwierzytelniania obsługują język polski, angielski i ukraiński.

Panel administratora **Gemini AI** oddziela konfigurację klucza od potwierdzonej dostępności: brak konfiguracji, skonfigurowano/nie sprawdzono, dostępne lub niedostępne. **Sprawdź dostępność** wysyła jedno minimalne zapytanie testowe, stosuje 10-sekundowy limit oczekiwania sieciowego i pokazuje czas sprawdzenia UTC w formacie lokalnym. Bezpieczne komunikaty rozróżniają odrzucony klucz, niedostępny model, limit zapytań, timeout, problemy sieci/dostawcy i nieprawidłową odpowiedź. Sprawdzenie może zużyć limit dostawcy; nie zawiera zgłoszeń, zdjęć ani rozmowy. Brak konfiguracji nie powoduje połączenia z dostawcą.

`GET /api/ai/status` tylko odczytuje ostatni wynik, a `POST /api/ai/check` rozpoczyna diagnostykę. Oba endpointy wymagają roli administratora. Nawigacja nie odpytuje Google. Diagnostyka korzysta ze wspólnego budżetu współbieżności Gemini, dopuszcza jedno sprawdzenie naraz między procesami i ma osobny limit stałego okna: 10 na minutę na klienta/użytkownika (`CITYREPORT_RATE_VERIFY`, odczytywany ze środowiska backendu). Odrzucone lub zajęte żądania zwracają 429 z `Retry-After` i zachowują poprzedni potwierdzony wynik. Wynik dotyczy ostatniego jawnego sprawdzenia, pozostaje w pamięci procesu serwera i wraca do stanu „nie sprawdzono” po restarcie backendu lub zmianie klucza/modelu. Zwykła analiza zdjęć i czat zachowują dotychczasowe działanie i nie aktualizują wyniku tej diagnostyki. Odpowiedzi statusu nie ujawniają poświadczeń ani surowych treści błędów dostawcy.

## Odrzucenie i uzasadnienia statusów

Administrator może wybrać `new`, `in_progress`, `resolved` lub `rejected` (zlokalizowane etykiety w edytorze). Odrzucenie wymaga uzasadnienia o długości 1–2000 znaków po usunięciu skrajnych białych znaków; pozostałe przejścia mogą mieć opcjonalne uzasadnienie. Status, powód, uwierzytelniony autor, czas UTC, historia i dziennik zapisują się atomowo. Mieszkaniec widzi uzasadnienia jako zwykły tekst wyłącznie w historii własnego zgłoszenia. Globalny dziennik zawiera identyfikatory bez treści uzasadnienia.

Administrator może przechodzić między wszystkimi czterema statusami. `POST /api/reports/{id}/status` przyjmuje `status`, opcjonalne `reason` i `expected_status_version`; odpowiedzi przeglądu/szczegółów zawierają `status_version`. Edytory przekazują tę wersję i otrzymują 409 po równoczesnej zmianie. Zapisy bez niej są serializowane blokadą zgłoszenia. Ten sam status jest operacją pustą zachowującą pierwotne uzasadnienie; odrzucenie nadal wymaga poprawnego powodu. Dodatkowe wyjaśnienia należy wysłać jako wiadomość. Łączne żądania wiadomości/statusu korzystają z tych samych reguł i zachowują ponowienia z UUID.

Odrzucenie zachowuje status powiązanej sprawy miejskiej i korespondencję. Zmiana służby i korespondencja pozostają dostępne, ale zmiana etapu lub utworzenie nowej sprawy miejskiej wymaga wcześniejszego ponownego otwarcia zgłoszenia. Migracja 5 zachowuje dane i wymaga czytnika schematu 5, aby starszy zapis nie omijał tej polityki. Testy: `python -B -m unittest discover -s tests -p test_report_status.py -v`.

## Preferencje językowe

Wybór języka jest dostępny na stronie logowania i w aplikacji. Nowa przeglądarka rozpoczyna po polsku niezależnie od języka przeglądarki. Jawny wybór gościa jest zapamiętywany lokalnie po odświeżeniu i wylogowaniu. Po zalogowaniu jawnie zapisana preferencja konta ma pierwszeństwo na wszystkich urządzeniach; wybór gościa może skonfigurować konto bez wcześniejszej jawnej preferencji. Nieudany zapis pokazuje komunikat umożliwiający ponowienie i zachowuje poprzedni wybór; opcjonalna synchronizacja przy logowaniu nie blokuje uwierzytelnienia. Zmiana języka zachowuje niewysłany formularz zgłoszenia.

Wspólne katalogi obejmują nawigację mieszkańca, pulpit, wyszukiwanie, wysyłanie, szczegóły i historię zgłoszeń, uwierzytelnianie, walidację, załączniki oraz aparat w języku polskim, angielskim i ukraińskim. Pasek preferencji konta umożliwia zmianę języka bez wylogowania. Zmiana zachowuje również hasła rejestracji i ich widoczność. Etykiety statusów i kategorii, odmiana liczebników oraz formaty dat i liczb używają tego samego języka; Gemini otrzymuje polecenie opisu zdjęcia w wybranym języku. Błędy dostawcy widoczne dla mieszkańca mają bezpieczne, przetłumaczone komunikaty bez szczegółów konfiguracji. Oryginalna treść zgłoszeń i wiadomości, własne nazwy kategorii, zapisane role kont i dotychczasowe pola API pozostają zachowane. Nawigacja administratora, zgłoszenia, przegląd priorytetów, dziennik, korespondencja miejska i narzędzia Gemini również korzystają z katalogów. Zmiana języka zachowuje wybór priorytetów, odpowiedzi AI i niewysłane szkice spraw miejskich. Czat otrzymuje polecenie odpowiedzi w wybranym języku; ukraińskie polecenia mapy są obsługiwane lokalnie. Rozbudowana strona ustawień konta pozostaje osobnym zadaniem. Migracja 4 dodaje preferencje kont i stałe identyfikatory domenowe; generowane kody statusów zgłoszeń śledzą również zapis przez zgodne starsze wersje. [Kontrakty lokalizacji i weryfikacja](LOCALIZATION.md) opisują szczegóły.

Testy lokalizacji obejmują zgodność katalogów i brakujące klucze interfejsu/API, przetłumaczoną walidację i bezpieczne błędy dostawcy oraz macierz przeglądarkową przy szerokościach 320, 390, 768 i 1440 px we wszystkich trzech językach. Uruchom `python -B -m unittest discover -s tests -p test_localization.py -v` oraz `python -B tests/browser_checks.py InterfaceChecks.test_resident_and_auth_locale_matrix` z opisanymi zależnościami testów przeglądarkowych. Testy używają danych syntetycznych i atrap dostawców.

## Zarządzanie zgłoszeniami mieszkańca

Mieszkaniec ma osobne strony **Pulpit** (`#/home`) i **Moje zgłoszenia** (`#/my-reports`). Lista obsługuje wyszukiwanie, filtry o stałych kodach statusów oraz sortowanie według daty utworzenia, ostatniej aktywności lub statusu. Wyszukiwanie, filtry, sortowanie i numer strony pozostają w adresie po odświeżeniu, logowaniu oraz przejściu wstecz/dalej. Karty zachowują obsługę myszy, dotyku i klawiatury, a historia pozostaje wewnątrz szczegółów zgłoszenia. Błąd ładowania umożliwia ponowienie; pusty wynik nie ukrywa filtrów.

Uwierzytelniony `GET /api/reports?q=...&status=all&sort=created&page=1` zwraca wyłącznie zgłoszenia bieżącego konta, po 50 na stronę. Identyfikatory sortowania to `created`, `activity` i `status`; ostatnia aktywność obejmuje utworzenie, wiadomości i zmiany statusu, bez migawek migracji. Odpowiedź nie zawiera pełnych zdjęć. Autoryzowany `/api/reports/{id}/thumbnail` udostępnia podgląd JPEG do 320 × 240 bez metadanych i bez zmiany oryginału. Inny mieszkaniec otrzymuje 404; wygasła sesja nie umożliwia podglądu. Testy API: `python -B -m unittest discover -s tests -p test_resident_reports.py -v`. Regresje tras i kart w przeglądarce obejmują 320, 390, 768 i 1440 px.

## Uruchomienie

Prywatny magazyn załączników korzysta z osobnego nazwanego wolumenu `attachments_data` w `/var/lib/cityreport/attachments`; wolumen PostgreSQL zachowuje dotychczasową tożsamość. Domyślne limity to 256 MiB na wysyłającego, 4 GiB łącznie, 10 GiB rezerwy fizycznego dysku oraz godzina przechowywania plików tymczasowych. Rezerwacje obejmują równoczesne przesyłanie, pliki tymczasowe i powiązane. Pliki mają losowe nazwy, prywatne uprawnienia i strumieniowe operacje wejścia/wyjścia. Dotychczasowe zdjęcia base64 pozostają bez zmian. Konfigurację określają `CITYREPORT_ATTACHMENT_USER_QUOTA_BYTES`, `CITYREPORT_ATTACHMENT_APP_QUOTA_BYTES`, `CITYREPORT_ATTACHMENT_MIN_FREE_BYTES` i `CITYREPORT_ATTACHMENT_STAGING_TTL`. Bez Dockera domyślna ścieżka to `.private/attachments` obok bazy; `CITYREPORT_ATTACHMENTS_DIR` może wskazywać katalog poza kodem i zasobami publicznymi.

`python dev.py attachments-cleanup --limit 100` usuwa wygasłe pliki tymczasowe i osierocone odnośniki w ograniczonych partiach, zachowując powiązane pliki. Wdrożenie zatrzymuje zapis aplikacji i sprawdza zgodny zestaw: zrzut bazy, manifest załączników i archiwum plików przed wymianą kontenerów; nieudana kopia uruchamia poprzedni backend. Retencja i odtwarzanie dotyczą całych zgodnych zestawów. [Pojemność, kopie i odtwarzanie załączników](ATTACHMENTS.md) opisują szczegóły. Migracja 6 wymaga czytnika schematu 6 i zachowuje zgłoszenia, zdjęcia oraz historię.

```powershell
python -m pip install -r requirements.txt
python app.py
```

Otwórz [http://127.0.0.1:8000](http://127.0.0.1:8000/). Po aktualizacji backendu uruchom proces Pythona ponownie i odśwież przeglądarkę. Start aplikacji dodaje brakujące tabele i kolumny bez usuwania zgłoszeń oraz kont. W systemie Windows komunikaty startowe używają UTF-8, także przy przekierowaniu do pliku.

## Uruchomienie w Dockerze

Start bazy korzysta teraz z uporządkowanych migracji z sumami kontrolnymi i trwałym rejestrem `schema_migrations`. Oczekujące zmiany schematu/danych oraz inicjalizacja startowa dzielą jedną transakcję i blokadę bazy; nieudany upgrade jest wycofywany bez zastępowania kont, zgłoszeń, zdjęć ani korespondencji miejskiej. Dotychczasowe naprawy starszego schematu i inicjalizacja kategorii domyślnych pozostają powtarzalne. `python dev.py db-status` sprawdza zgodność bez zapisu, a `python dev.py db-migrate` jawnie wykonuje standardowy upgrade startowy. Kolejne migracje funkcji deklarują najstarszą zgodną wersję czytnika schematu; niezgodne starsze wydania odmawiają startu. [Instrukcja migracji i odtwarzania](MIGRATIONS.md) opisuje tworzenie migracji, preflight, pełne kopie, sprawdzone próby odtworzenia i ograniczenia cofania obrazów. Tożsamość produkcyjnego wolumenu PostgreSQL pozostaje bez zmian. Regresje używają syntetycznych danych SQLite/PostgreSQL, w tym równoczesnego startu i kontrolowanej awarii; weryfikacja deweloperska nie wykonuje migracji ani wdrożenia na produkcji.

Docker Compose uruchamia trzy usługi, każdą z osobnym plikiem Dockerfile.

| Usługa | Dockerfile | Przeznaczenie |
| --- | --- | --- |
| frontend | Dockerfile.frontend | Nginx udostępnia pliki statyczne i przekazuje żądania API |
| backend | Dockerfile.backend | Aplikacja Python 3.13 z obsługą PostgreSQL |
| database | Dockerfile.database | PostgreSQL 17 z trwałym magazynem danych |

Zainstaluj Docker z obsługą Compose (w Windows Docker Desktop z kontenerami Linux), a następnie wykonaj polecenia w katalogu projektu.

```powershell
docker compose up --build --wait --remove-orphans
docker compose ps
```

Otwórz [http://127.0.0.1:8000](http://127.0.0.1:8000/). Tylko port frontendu jest opublikowany, na localhost. Backend i baza komunikują się przez sieć Compose. Najpierw zatrzymaj inny serwer zajmujący port 8000. Uruchomienie czeka na pozytywne kontrole stanu bazy i backendu.

PostgreSQL tworzy nową bazę w wolumenie `cityreport_postgres_data`. Istniejące bazy SQLite, w tym wcześniejszy wolumen Docker `cityreport_data`, pozostają oddzielne i nie są automatycznie importowane. Dane pozostają po odtworzeniu kontenerów i po `docker compose down`. Polecenie `docker compose down -v` usuwa wolumen PostgreSQL.

Opcjonalne ustawienia umieść w lokalnym pliku `.env`, wykluczonym z Git i obrazów Docker.

```dotenv
POSTGRES_PASSWORD=cityreport-local
GEMINI_API_KEY=your-key
GEMINI_MODEL=gemini-3.5-flash-lite
CITYREPORT_RESIDENT_PASSWORD=CityReport123!
CITYREPORT_ADMIN_PASSWORD=CityReportAdmin123!
CITYREPORT_PHOTON_URL=https://photon.komoot.io
```

Pomiń ustawienia, aby użyć wartości domyślnych. Hasło PostgreSQL musi być bezpieczne do użycia w URL, ponieważ Compose umieszcza je w `DATABASE_URL`. Ustaw je przed pierwszym uruchomieniem bazy. Późniejsza zmiana wymaga także aktualizacji hasła użytkownika w bazie. Hasła kont demonstracyjnych są ustawiane tylko wtedy, gdy brakuje ich skrótów. Gemini wymaga prawidłowego klucza API i internetu. Mapy i wyszukiwanie adresów również korzystają z usług zewnętrznych.

```powershell
docker compose logs --tail 50 backend
docker compose exec backend python dev.py --help
docker compose down
```

Po zmianie kodu lub konfiguracji ponownie wykonaj powyższe polecenie uruchomienia z budowaniem. Aby uruchomić istniejące testy regresji SQLite w obrazie backendu z PowerShell, wyłącz dla procesu testowego połączenie PostgreSQL i przekazywanie HTML do frontendu.

```powershell
docker compose run --rm --no-deps -e DATABASE_URL= -e CITYREPORT_FRONTEND= -e GEMINI_API_KEY= -v "${PWD}:/workspace:ro" -w /workspace backend python -B -m unittest discover -s tests
```

Uruchamiaj pełny zestaw regresji SQLite w Pythonie 3.13, zgodnie z CI; zależność do walidacji obrazów nie obsługuje Pythona 3.9. Integrację PostgreSQL sprawdź osobno przez działający frontend. Test tworzy tymczasowe zgłoszenie i sprawę miejską, sprawdza transakcje i wylogowanie, a następnie usuwa utworzone zgłoszenie i sprawę.

```powershell
Get-Content -Raw docker/verify.py | docker compose exec -T backend python -
```

Bezpośrednie uruchomienie `python app.py` nadal domyślnie korzysta z SQLite. `CITYREPORT_HOST` ma wartość domyślną `127.0.0.1`, a `CITYREPORT_DATA_DIR` wskazuje katalog projektu. Własny katalog danych musi istnieć i mieć uprawnienia do zapisu. Aby użyć PostgreSQL poza Dockerem, zainstaluj `requirements.txt` i ustaw `DATABASE_URL`. `CITYREPORT_FRONTEND=1` przekazuje udostępnianie HTML do Nginx i jest włączone tylko w obrazie backendu.

## CI i CD

Workflowy GitHub Actions znajdują się w `.github/workflows/ci.yml` i `.github/workflows/cd.yml`.

**CI** uruchamia się po pushu, dla pull requestów i ręcznie. Korzysta z Pythona 3.13 do zestawu regresji SQLite oraz Node.js 24 do kontroli składni JavaScript aplikacji. Kontrola pip-audit z przypiętą wersją odrzuca znane podatności w zależnościach Python. Pierwsze zadanie wykonuje też zestaw regresji przeglądarkowych Playwright na tymczasowej bazie i z atrapą Gemini, obejmujących nawigację komputerową i mobilną, karty oraz wysyłanie zdjęć. Drugie zadanie buduje trzy obrazy Docker, uruchamia izolowany zestaw z PostgreSQL, czeka na pozytywne kontrole stanu i wykonuje `docker/verify.py` przez Nginx. Integracja obejmuje logowanie, rejestrację, uprawnienia mieszkańca, tworzenie zgłoszeń, priorytety, korespondencję miejską, wycofanie transakcji i wylogowanie. Korzysta z danych testowych i nie wymaga klucza Gemini. Logi kontenerów są przechowywane jako artefakty przez siedem dni, a kontenery i wolumen testowy są usuwane po zadaniu.

`compose.ci.yaml` zastępuje port frontendu losowym portem localhost. Projekt CI ma nazwę `cityreport-ci` i jest oddzielony od lokalnej aplikacji i jej bazy. Wymaga wersji Compose obsługującej `!override`. Aby odtworzyć sprawdzenie kontenerów w PowerShell, wykonaj poniższe polecenia w katalogu repozytorium.

```powershell
docker compose -p cityreport-ci -f compose.yaml -f compose.ci.yaml up --build --wait --wait-timeout 180
Get-Content -Raw docker/verify.py | docker compose -p cityreport-ci -f compose.yaml -f compose.ci.yaml exec -T backend python -
docker compose -p cityreport-ci -f compose.yaml -f compose.ci.yaml down --volumes --remove-orphans
```

**Dostarczanie CD** uruchamia się automatycznie po udanym CI dla pushu do `main`, również po scaleniu pull requestu z `prod`. CI zapisuje trzy przetestowane obrazy jako artefakt; CD publikuje dokładnie te obrazy w GHCR, a następnie wdraża to samo SHA na istniejący serwer AWS Lightsail przez SSH. Pull requesty, nieudane CI, pushe do innych gałęzi i ręcznie uruchomione CI nie mogą publikować ani wdrażać. CD używa repozytoryjnego `GITHUB_TOKEN` z uprawnieniem `packages: write` do publikacji; konto Docker Hub nie jest potrzebne. Wdrożenie rozpoczyna się po testach i publikacji, więc zmiany trafiają na stronę kilka minut po scaleniu.

Dla tego repozytorium publikowane obrazy to `ghcr.io/backgroundshell/city-report-frontend`, `ghcr.io/backgroundshell/city-report-backend` i `ghcr.io/backgroundshell/city-report-database`. Każdy otrzymuje tagi `sha-<pełny-SHA-commita>` i `main`. Tag commita identyfikuje wersję kodu, a `main` wskazuje ostatnio dostarczone obrazy. Budowane są tylko obrazy Linux AMD64. Odwołania do obrazów są wypisywane w podsumowaniu zadania CD.

Oba workflowy muszą być dostępne na `main`, która musi też pozostać domyślną gałęzią GitHub. GitHub wymaga obecności workflowu CD `workflow_run` na domyślnej gałęzi. Ustawienia repozytorium lub organizacji muszą zezwalać na Actions i publikowanie pakietów. Istniejące pakiety mogą wymagać nadania temu repozytorium dostępu Actions. Zewnętrzne akcje są przypięte do hashy commitów.

Zadanie `deploy` wymaga udanej publikacji, pobiera przetestowane SHA z main i przed połączeniem z AWS sprawdza, czy nadal jest to aktualne main. Starsze udane uruchomienie nie wdroży się ponad nowszym wydaniem main. Wspólna grupa współbieżności `cityreport-delivery` szereguje publikację i wdrożenie bez przerywania trwającej aktualizacji serwera. Sekrety produkcji trafiają wyłącznie do kroku wdrożenia; dane dostępowe hostingu nie są zapisywane w repozytorium.

Materiały źródłowe obejmują [instrukcję publikowania obrazów GitHub](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images), [dokumentację workflow_run](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run) oraz [dokumentację łączenia plików Compose](https://docs.docker.com/reference/compose-file/merge/).

## Automatyczne wdrożenie AWS Lightsail

Wdrożenie jest przeznaczone dla istniejącej instancji Lightsail `CityReport` w `eu-north-1`, z systemem Linux AMD64, użytkownikiem SSH `ubuntu`, katalogiem aplikacji `/home/ubuntu/cityreport` i projektem Compose `cityreport-production`. Adres produkcji to https://cityreport.duckdns.org. Automatyzacja aktualizuje istniejący serwer i nie tworzy zasobów AWS. `deploy/Caddyfile.example` opisuje hostowe proxy Caddy do `127.0.0.1:8000`.

Jednorazowa konfiguracja GitHub używa środowiska `production` ograniczonego do `main`. Aby wdrożenie było automatyczne, środowisko nie może wymagać ręcznych recenzentów ani czasu oczekiwania. Ustaw poniższe zmienne repozytorium i sekrety środowiska production:

| Rodzaj | Nazwa | Wartość |
| --- | --- | --- |
| Zmienna | `AWS_HOST` | Publiczny/statyczny IP Lightsail albo nazwa hosta SSH |
| Zmienna | `AWS_USER` | `ubuntu` |
| Zmienna | `AWS_DEPLOY_PATH` | `/home/ubuntu/cityreport` |
| Opcjonalna zmienna | `AWS_SSH_PORT` | Domyślnie `22` |
| Sekret środowiska | `AWS_SSH_PRIVATE_KEY` | Dedykowany prywatny klucz wdrożeniowy SSH bez hasła |
| Sekret środowiska | `AWS_SSH_KNOWN_HOSTS` | Zweryfikowany wpis klucza hosta OpenSSH dla danego hosta i portu |

Dodaj wyłącznie publiczny klucz wdrożeniowy do `~/.ssh/authorized_keys` użytkownika serwera. Publiczny klucz hosta odczytaj w uwierzytelnionym terminalu Lightsail, np. `sudo cat /etc/ssh/ssh_host_ed25519_key.pub`, a w sekrecie known-hosts poprzedź go nazwą hosta lub IP. Dla innego portu użyj `[host]:port`. Workflow ściśle sprawdza klucz hosta i nie ufa niezweryfikowanemu skanowi sieci. Serwer musi dopuszczać SSH z runnera GitHub, a użytkownik musi mieć nieinteraktywny dostęp sudo. Klucz dostępu do API AWS nie jest potrzebny. Po zmianie publicznego IP Lightsail zaktualizuj zmienną hosta i jej zweryfikowany wpis klucza.

Po scaleniu `prod` do `main` obserwuj **CityReport CI**, następnie **CityReport CD → Deploy tested release to AWS Lightsail**. Scalenie musi zawierać oba workflowy i `deploy/deploy-from-ci.sh`. Brak konfiguracji, błąd SSH, niepoprawna kopia bazy albo nieudane kontrole stanu powodują widoczne niepowodzenie CD. Sam push do `prod` nie aktualizuje istniejącej strony.

`compose.production.yaml` uruchamia obrazy CD z tagiem commita, z automatycznym restartem kontenerów, ograniczeniem rozmiaru logów i trwałym wolumenem PostgreSQL. Porty backendu i bazy są prywatne. Frontend domyślnie używa `127.0.0.1:8000` dla hostowego reverse proxy HTTPS. Zmienne `APP_BIND_ADDRESS` i `APP_PORT` pozwalają zmienić ten adres. Publiczny DNS, HTTPS i reguły zapory są zarządzane w istniejącym środowisku AWS/Caddy i nie zostały zmienione podczas lokalnego audytu. Sam plik Compose nie zapewnia TLS.

Na serwerze skopiuj `.env.production.example` do `.env.production`, ustaw unikalne hasła bazy i kont demonstracyjnych oraz tag wydania. Hasło bazy musi być bezpieczne do użycia w URL, ponieważ trafia do `DATABASE_URL`. Chroń plik, np. poleceniem `chmod 600 .env.production`. Rzeczywiste pliki `.env` i `.env.*`, katalog `.aws/`, prywatne pliki `.pem` i `.key`, katalog kopii zapasowych i znacznik wdrożonego tagu są wykluczone z Git. Przykładowe szablony środowiska nadal można śledzić. Pliki środowiska i kluczy są też wykluczone z kontekstu budowania Docker, również wewnątrz dozwolonych katalogów źródłowych. Gemini jest opcjonalne i wymaga własnego klucza API. Hasła istniejącej bazy nie można zmienić przez samą edycję pliku środowiska.

Na hoście Linux muszą być zainstalowane Docker Engine i Compose. Serwer musi mieć możliwość pobrania opublikowanych obrazów GHCR. Dla prywatnych pakietów zaloguj Docker kontem z dostępem do odczytu pakietów. [Instrukcja instalacji Docker na Ubuntu](https://docs.docker.com/engine/install/ubuntu/) opisuje konfigurację Dockera.

Po opublikowaniu obrazów i skonfigurowaniu pliku środowiska polecenie wdrożenia na hoście wygląda następująco.

```bash
bash deploy/deploy.sh sha-<pełny-SHA-commita>
```

Zastąp przykładowy tag dokładnym tagiem `sha-` z CD. Opcjonalny drugi argument wskazuje inny plik środowiska. Skrypt blokuje wdrożenie, pobiera trzy obrazy, zatrzymuje zapis aplikacji i kopiuje działającą bazę oraz wolumen plików do `backups/`. Sprawdza zrzut bazy, manifest plików i archiwum przed uruchomieniem wydania, kontrolą stanu i zapisem `.deployed-image-tag`. Nieudana kopia uruchamia poprzedni backend i blokuje wymianę. Zatrzymana baza lub brak jej kontenera przy istniejącym wydaniu zatrzymuje wdrożenie. Kopie wymagają ochrony poza serwerem i retencji kompletnych zestawów.

Automatyczne wdrożenie przesyła na serwer wyłącznie `compose.production.yaml` i `deploy/deploy.sh`, do `.releases/sha-<SHA>/`. Używa przetestowanego manifestu, natomiast `CITYREPORT_DEPLOY_ROOT` zachowuje plik środowiska, kopie, blokadę i znacznik udanego wydania w istniejącym katalogu aplikacji. Aktualizacje automatyczne ustawiają `CITYREPORT_REQUIRE_EXISTING=1`: brak kontenera bazy produkcyjnej zatrzymuje proces zamiast tworzyć nowe puste wdrożenie. Istniejący wolumen `cityreport-production_postgres_data` i serwerowa konfiguracja Gemini są zachowane. Runner nie przesyła pliku środowiska, bazy ani sekretów aplikacji. Katalogi poszczególnych wydań pozostają do przeglądu; nieudana kontrola stanu zachowuje poprzedni znacznik sukcesu, ale nie odtwarza automatycznie zawartości bazy.

Pierwsze wdrożenie korzysta z nowego wolumenu `cityreport-production_postgres_data`, danych demonstracyjnych i osobnego wolumenu plików `cityreport-production_attachments_data`. Istniejące bazy lokalne nie są automatycznie przesyłane ani migrowane. Zmiana obrazów zachowuje oba wolumeny. Starszy obraz może działać tylko przy zgodnej wersji czytnika schematu; niezgodne cofnięcie wymaga pasującego zestawu kopii bazy i załączników sprzed aktualizacji. Sam tag obrazu nie odwraca zmian danych.

Manifest produkcyjny, integrację aplikacji i zgodne odtworzenie PostgreSQL/plików sprawdzono lokalnie na danych jednorazowych. CI sprawdza składnię wdrożenia i konfigurację Compose. Dostęp do hosta docelowego, uprawnienia rejestru, publiczny HTTPS i chmurowe CD wymagają weryfikacji we właściwym środowisku; lokalna implementacja nie wdraża do AWS. `.gitattributes` zachowuje linuksowe zakończenia linii. Lokalne pliki `cityreport.db` i `projektflow.db` pozostają niezmienionymi ignorowanymi danymi wykonawczymi, wykluczonymi ze źródeł i obrazów. Opublikowane wersje historyczne wymagają osobnej, uzgodnionej oceny.

## Wygląd panelu i nawigacja

Struktura stron nawiązuje do [szablonu Themesberg Figma Admin Dashboard](https://themesberg.com/product/figma/admin-dashboard-template). Dokładny wskazany węzeł Figma był niedostępny, dlatego układ oparto na opublikowanym podglądzie autora i przykładach panelu. Aplikacja zachowuje pierwotną niebieską i granatową paletę. Czcionka Inter jest udostępniana lokalnie z licencją w `static/fonts/LICENSE.txt`. Wspólne reguły wyglądu znajdują się w `static/dashboard.css`, a interakcje panelu w `static/workspace.js`.

Układ na komputerze ma stały pasek boczny z ikonami sekcji, licznikiem zgłoszeń i skrótami do pulpitu, zgłoszeń, mapy, korespondencji miejskiej, asystenta oraz historii operacji. Przyklejony nagłówek zawiera logo **CR** 32 × 32 px, wyszukiwarkę zgłoszeń, profil i wylogowanie. Wyszukiwarka obejmuje tylko zgłoszenia widoczne dla zalogowanego użytkownika i otwiera ich szczegóły. Na telefonie jest ukryta. Wyszukiwanie i filtrowanie statusów administratora pozostaje dostępne w panelu zgłoszeń na telefonie.

Nawigacja administratora otwiera cztery niezależne widoki. **Pulpit** używa `#/admin` i pokazuje wykres z 14 dni, ostatnie zgłoszenia, podsumowania statusów oraz wskaźnik konfiguracji Gemini dostępny tylko dla administratora. **Zgłoszenia** używają `#/admin/reports` i zawierają tabelę, filtry, sortowanie, edycję statusów i priorytetów oraz kategorie. **Mapa miasta** używa `#/admin/map` i zawiera mapę z kontrolkami. **Dziennik operacji** używa `#/admin/audit` i pokazuje ostatnie 50 wpisów zwróconych przez backend. Widoczny jest tylko wybrany widok. Linki zmieniają trasę i nie służą do przewijania strony.

Dziennik operacji wskazuje zalogowanego autora nazwą i stałym numerem konta albo jawnie oznacza działania systemu i archiwalne wpisy o nieznanym autorze. Po usunięciu konta pozostaje jego numer. Zdarzenia zapisują stałe kody, czas UTC i ograniczony kontekst, np. numery zgłoszenia i sprawy, status, priorytet, służbę i kierunek wiadomości. Widok tłumaczy etykiety, pokazuje czas lokalny z dostępną wartością UTC i odsyła do powiązanych zgłoszeń. Nowe wpisy nie zawierają treści wiadomości, tytułów zgłoszeń, adresów e-mail, poświadczeń ani zapytań do AI. Dawne opisy pozostają bez zmian. Mieszkańcy nie otrzymują globalnego dziennika i nie mogą wybrać autora wpisu. Zapis zgłoszenia, statusu, priorytetu, kategorii i korespondencji miejskiej odbywa się w tej samej transakcji co wpis w dzienniku; błąd wpisu wycofuje zmianę.

Migracja dziennika nr 2 zachowuje istniejące wiersze oraz dodaje odwołania do autorów i indeksy. Wymaga czytnika schematu w wersji 2: przed aktualizacją zatrzymaj starsze procesy zapisujące; nie cofaj aplikacji do czytnika 1 na zaktualizowanej bazie. Jeśli konieczny jest powrót do takiej wersji, skorzystaj z [instrukcji migracji](MIGRATIONS.md) i sprawdzonej kopii sprzed aktualizacji. Regresje obejmują dwóch administratorów, podrobione pola, odmowę dostępu mieszkańcowi, autorów systemowych i archiwalnych, usunięte konta, błędy zapisu dziennika, trwałość PostgreSQL oraz trasę dziennika przy szerokościach 320, 390 i 1440 px.

Strona mieszkańca zaczyna się od podsumowań i listy zgłoszeń, z poradnikiem i przyciskiem zgłoszenia obok. Cała karta zgłoszenia jest natywnym linkiem do szczegółów, obsługującym mysz, dotyk, klawisz Enter i standardowe zachowanie linków. Niezależne przyciski, pola i inne linki wewnątrz karty zachowują własne działania. Szczegóły oddzielają opis i dokumentację zdjęciową od bocznego panelu informacji o sprawie. Formularz zgłoszenia grupuje opis problemu, lokalizację i zdjęcie oraz ma oddzielną stopkę z działaniem. Korespondencja miejska korzysta ze wspólnego panelu listy spraw i rozmowy. Asystent ma boczny panel pytań i obszar rozmowy z polem wiadomości. Logowanie ma wyśrodkowaną kartę.

Przy szerokości do 1050 px **Menu** rozwija sekcje i opcje konta. Enter i Spacja aktywują przycisk. Escape zamyka menu i przywraca fokus. Wybranie sekcji lub otwarcie formularza również zamyka menu. Trasy obsługują odświeżanie, przyciski wstecz/dalej, linki bezpośrednie i powrót po logowaniu. Aktywna pozycja menu oraz główny nagłówek aktualizują się razem. Mieszkańcy nie mogą otwierać widoków administratora.

## Układ responsywny

Szerokość treści na szerokich monitorach jest ograniczona do 1800 px. Na mniejszych ekranach panele pulpitu, lista spraw, asystent i szczegóły ustawiają się pionowo. Przy szerokości do 650 px karty podsumowania tworzą dwie kolumny, a wiersze zgłoszeń administratora zmieniają się w karty z etykietami i widoczną edycją statusu oraz priorytetu. Formularze mają jedną kolumnę, pola używają tekstu 16 px, a główne działania na telefonie mają wysokość co najmniej 44 px. Kategorie przewijają się wewnątrz panelu. Długie okna formularzy przewijają własną treść i blokują przewijanie tła.

Sprawdź szerokości 320, 390, 768, 1024 i 1440 px. Sprawdź obie role, każdą sekcję administratora, szczegóły, formularz mieszkańca, nową sprawę miejską i logowanie. Strona nie powinna przewijać się poziomo. Sprawdź wyszukiwanie, brak wyników, filtr statusu, sortowanie, zapis statusu i aktualizację podsumowań. Sprawdź każdą niezależną trasę administratora, linki bezpośrednie, odświeżanie, przyciski wstecz/dalej, klawiaturę, Escape i przywracanie fokusu. Preferencja ograniczonego ruchu wyłącza przejścia.

## Kategorie

Panel administratora **Kategorie** służy tylko do odczytu: pokazuje nazwy kategorii i liczbę zgłoszeń, bez kontrolek edycji kategorii. Domyślne nazwy i kolory są zdefiniowane w `DEFAULT_CATEGORIES` w pliku `app.py`. Przy każdym uruchomieniu brakujące nazwy są dodawane zarówno do nowej, jak i istniejącej bazy, z zachowaniem identyfikatorów i kolorów istniejących kategorii, własnych kategorii oraz przypisania zgłoszeń. Po dodaniu kategorii domyślnej uruchom backend ponownie i odśwież stronę. Edycja lub usunięcie definicji nie zmienia nazwy ani koloru istniejącej kategorii i jej nie usuwa.

Dotychczasowa kategoria **Droga i chodnik** jest migrowana do osobnych kategorii **Droga** i **Chodnik**. Zgłoszenia, których tytuły jednoznacznie wskazują chodnik lub trotuar, trafiają do kategorii **Chodnik**; opis jest sprawdzany, gdy tytuł nie wskazuje ani drogi, ani chodnika. Zgłoszenia wspominające oba rodzaje miejsc lub żaden z nich pozostają w kategorii **Droga**. Dotychczasowe przypisania do osobnych kategorii pozostają bez zmian. Identyfikatory i pozostałe dane zgłoszeń są zachowane.

| Kategoria | Przykłady |
| --- | --- |
| Droga | Dziury w jezdni, uszkodzona nawierzchnia drogowa |
| Chodnik | Nierówne płyty, uszkodzona nawierzchnia chodnika |
| Oświetlenie | Niedziałające latarnie |
| Czystość | Śmieci, przepełnione kosze, dzikie wysypiska |
| Zieleń | Uszkodzone drzewa, zaniedbane tereny zielone |
| Oznakowanie i sygnalizacja | Uszkodzone znaki, niesprawne światła drogowe |
| Parkowanie | Zastawione chodniki, uszkodzona infrastruktura parkingowa |
| Transport publiczny | Uszkodzone przystanki, wiaty, tablice z rozkładem jazdy |
| Infrastruktura rowerowa | Uszkodzone drogi rowerowe i stojaki |
| Mała architektura | Zniszczone ławki, słupki, elementy wyposażenia przestrzeni publicznej |
| Place zabaw i rekreacja | Uszkodzone urządzenia na placach zabaw i siłowniach plenerowych |
| Inne | Problemy niepasujące do pozostałych kategorii |

Endpoint `POST /api/categories`, dostępny wyłącznie dla administratora, nadal przyjmuje `name` i opcjonalny `color`; jego uprawnienia i działanie pozostają bez zmian.

## Sortowanie zgłoszeń administratora

W **Panelu obsługi** wybierz **Sortuj według** nad tabelą **Wszystkie zgłoszenia**, aby uporządkować wpisy według daty (od najnowszych lub najstarszych), priorytetu (od najwyższego lub najniższego), statusu (od nowych do rozwiązanych lub odwrotnie), tytułu albo kategorii (A–Z lub Z–A, zgodnie z polskim alfabetem). Przy jednakowych wartościach zgłoszenia są porządkowane malejąco według numeru. Domyślnie najnowsze zgłoszenia są pierwsze.

Wybrana kolejność pozostaje aktywna przy przechodzeniu między widokami oraz zapisywaniu zmian statusu i priorytetu; zmienione zgłoszenia trafiają na odpowiednie miejsca. Odświeżenie strony przywraca kolejność od najnowszych.

## Lokalizacje zgłoszeń i mapy

Okno **Nowe zgłoszenie** ma szerokość do 800 px i dopasowuje się do mniejszych ekranów, zachowując odstęp od ich krawędzi.

W formularzu wpisz ulicę i miejscowość, kliknij **Szukaj** i wybierz adres, jeśli pojawi się kilka wyników. Możesz też kliknąć mapę lub wybrać **Użyj mojej lokalizacji (GPS)**. GPS wymaga zgody przeglądarki oraz HTTPS lub localhost. Wskazany punkt można zapisać także wtedy, gdy w pobliżu nie ma adresu. Formularz pokazuje najbliższy adres w polu adresu i przy pinezce, a zgłoszenie zachowuje dokładne współrzędne wybranego punktu.

Przycisk **Otwórz lokalizację na mapie** w szczegółach zgłoszenia otwiera interaktywną mapę wewnątrz CityReport. Zamknij ją przyciskiem lub klawiszem Esc, aby wrócić do szczegółów.

Po wybraniu zdjęcia w formularzu **Zgłoś problem w mieście** pojawia się jego miniatura. Po wysłaniu zgłoszenia zdjęcie jest wyświetlane pod nagłówkiem **Zdjęcie problemu** na stronie szczegółów zgłoszenia. Zgłoszenia bez zdjęcia pokazują jasny komunikat o jego braku.

Mapa administratora obejmuje zgłoszenia wszystkich mieszkańców. Pojedyncza pinezka wskazuje status zgłoszenia. Pinezka z liczbą grupuje zgłoszenia o identycznych współrzędnych. Bliskie punkty o różnych współrzędnych mają osobne pinezki. Kliknij pinezkę, aby otworzyć listę zgłoszeń z zapisanymi priorytetami, lub wybierz **Pokaż wszystkie**, aby objąć wszystkie zgłoszenia na mapie. Zgłoszenia bez współrzędnych znajdziesz na liście pod mapą.

Mapa w panelu ma wysokość 300 px i na komputerze znajduje się obok podsumowania kategorii. Na telefonach te panele ustawiają się pionowo. Zmień rozmiar okna, aby sprawdzić mapę, przyciski i znaczniki po zmianie rozmiaru lub otwarciu nawigacji.

Mapa pobiera kafelki OpenStreetMap. Backend wysyła wyszukiwany adres lub wybrany punkt do usługi Photon. Własną instancję można wskazać zmienną `CITYREPORT_PHOTON_URL`.

## Zapisane priorytety zgłoszeń

Każde nowe i istniejące zgłoszenie ma zapisany priorytet: **Krytyczny**, **Wysoki**, **Średni** lub **Niski** (`critical`, `high`, `medium`, `low`). Domyślny priorytet to **Średni**.

Priorytety są widoczne tylko dla administratora, który może je zmieniać w tabeli panelu obsługi lub w szczegółach zgłoszenia. Administrator widzi je też na kartach zgłoszeń, w dymkach mapy i w sprawach miejskich. Karty i szczegóły zgłoszeń mieszkańca pokazują status naprawy bez informacji o priorytecie; odpowiedzi API dla mieszkańca pomijają pola priorytetu.

W **Asystencie AI** wybierz **Zaproponuj priorytety** i sprawdź propozycje oraz uzasadnienia. Każda karta ma pole zatwierdzenia. Zostaw zaznaczone tylko zgłoszenia, z którymi się zgadzasz, i wybierz **Zapisz wybrane**. Możesz na przykład zatwierdzić zgłoszenia 1 i 3, pozostawiając zgłoszenie 2 bez zmian. **Zapisz wszystkie** zatwierdza wszystkie pozostałe propozycje niezależnie od zaznaczenia. Przy dłuższej analizie użyj przycisków zaznaczania i odznaczania wszystkich kart. Początkowo wszystkie propozycje są zaznaczone.

Analiza obejmuje domyślnie wszystkie nierozwiązane zgłoszenia. Aby ocenić jedną sprawę, wybierz **Zaproponuj priorytet przez AI** w jej szczegółach lub wpisz np. „Zaproponuj priorytet dla zgłoszenia #17”. Wskazane zgłoszenie może być również rozwiązane. Zwykłe pytanie „Jaki priorytet ma zgłoszenie #17?” odczytuje aktualny stan bez uruchamiania zapisu.

Sama analiza niczego nie zmienia. Każdy zapis zatwierdza w jednej transakcji tylko wybrane propozycje; odznaczone zgłoszenia nie są zmieniane ani sprawdzane w tym zapisie. Zapisane karty są oznaczane i blokowane. Pozostałe propozycje można zatwierdzić później, w ciągu pierwotnych 30 minut ważności analizy. Może to zrobić tylko administrator, który ją wygenerował. Zmiana wybranego zgłoszenia od czasu analizy odrzuca bieżący zapis w całości, bez częściowych aktualizacji; wcześniej zatwierdzone karty pozostają zapisane. Zmiany odznaczonych zgłoszeń nie blokują zatwierdzania innych. Powtórzenie zatwierdzonej propozycji nie nadpisuje późniejszych ręcznych zmian. Błędy modelu i niepełne wyniki nie zmieniają priorytetów.

Priorytety utrzymują się po odświeżeniu i restarcie aplikacji. W szczegółach administrator widzi, czy priorytet jest domyślny, ustawiony ręcznie czy zatwierdzony na podstawie propozycji AI, a także uzasadnienie propozycji; zmiana ręczna zastępuje poprzednie uzasadnienie. Zmiany są zapisywane w dzienniku operacji. Zapis priorytetu nie zmienia statusu naprawy.

## Kontakt z miastem — lokalna demonstracja

Administrator ma dodatkową zakładkę **Kontakt z miastem**. Wybierz **Nowa sprawa**, wskaż zgłoszenie mieszkańca, właściwą służbę oraz pierwszą wiadomość. Tę samą sprawę można otworzyć przyciskiem **Kontakt ze służbami miejskimi** w szczegółach zgłoszenia. Każde zgłoszenie ma jedną sprawę; ponowne użycie przycisku otwiera jej historię.

W sprawie zapiszesz kolejne wiadomości i ręcznie dodasz **Odpowiedź służb (demo)**. Możesz zmienić służbę oraz etap: **Otwarta**, **W realizacji**, **Zakończona**. Etapy odpowiadają statusom zgłoszenia **Nowe**, **W toku**, **Rozwiązane** i są synchronizowane w obie strony. Lista obsługuje wyszukiwanie i filtrowanie, a korespondencja pozostaje dostępna po odświeżeniu strony.

To lokalny tryb demonstracyjny: wiadomości nie są wysyłane do urzędu, a odpowiedzi nie pochodzą z zewnętrznej usługi. Dostęp do widoku i endpointów `/api/city/` mają wyłącznie administratorzy. Historia, autorzy wpisów i zmiany etapów są zapisywane w bazie oraz dzienniku operacji. Usunięcie zgłoszenia usuwa też jego sprawę i wiadomości.

## Rozmowa i historia statusu zgłoszenia

Mieszkaniec może odpowiadać w szczegółach własnego zgłoszenia otwartego z **Moich zgłoszeń**. Formularz korzysta ze wspólnej prywatnej historii i ponowień z UUID; nie udostępnia administracyjnych pól statusu ani rodzaju odpowiedzi. Szkic przetrwa nawigację w obrębie strony i nieudane wysłanie, a powrót do listy zachowuje filtry. Administrator widzi odpowiedź mieszkańca w tej samej chronologicznej historii z odróżnioną rolą autora. Komunikacja pozostaje wewnątrz zgłoszeń. Formularz ma prywatny punkt integracji załączników/aparatu dla kolejnych funkcji; obecnie wysyła odpowiedzi tekstowe.

Administrator może odpowiadać w szczegółach zgłoszenia za pomocą tłumaczonego formularza wiadomości, postępu, planowanych/wykonanych prac, potwierdzenia naprawy, wyjaśnień i próśb o informacje. Sam tekst zachowuje status; opcjonalna zmiana statusu korzysta z atomowej historii/dziennika i zasad uzasadnienia odrzucenia. Szkic pozostaje w pamięci strony podczas nawigacji i ponawiania. Ponowienia używają tego samego UUID i treści żądania, również po utracie odpowiedzi, aby zapisana wiadomość nie była duplikowana. Tekst szkicu nie trafia do local storage. Cztery strony administratora pozostają niezależne.

Szczegóły zgłoszenia zawierają osobną, autoryzowaną historię wiadomości mieszkańca/administratora i zmian statusu. Wpisy są uporządkowane według czasu UTC i numeru, daty wyświetlają się lokalnie, a tekst jest traktowany jako dane. Historia ma strony po 50 wpisów oraz obsługę ponowienia odczytu. Demonstracyjna korespondencja ze służbami miejskimi pozostaje oddzielna i dostępna tylko administratorom. Istniejące zgłoszenia otrzymują jawny zapis stanu z chwili uruchomienia historii, bez wymyślania pierwotnego autora czy wcześniejszej zmiany statusu. Nieznany tekst starego statusu zostaje zachowany. Rola jest utrwalana przy zapisie zdarzenia, a numer autora pozostaje po usunięciu konta. Czyszczenie globalnego dziennika operacji nie usuwa historii zgłoszeń.

`GET /api/reports/{id}/history?limit=50&after={event_id}` zwraca `events` oraz `next_cursor`. Domyślny limit to 50, maksymalny 100; przekazuj otrzymany kursor, dopóki nie będzie pusty (`null`). Odczyt, kursor i zapis wymagają własności zgłoszenia lub roli administratora; inny mieszkaniec otrzymuje 404. Odpowiedź zawiera listę metadanych `attachments`, obecnie pustą; API rozmowy nie osadza filmów ani dowodów base64 w JSON.

`POST /api/reports/{id}/messages` przyjmuje `body` (1–4000 znaków po przycięciu), UUID `request_id`, opcjonalny `type` i `status` dostępny tylko administratorowi (`new`, `in_progress`, `resolved`). Przy ponowieniu zachowaj identyfikator: ten sam efektywny zapis zwraca pierwotny wpis z `replayed: true`; zmieniona treść powoduje konflikt 409. Równoczesne ponowienia są serializowane dla danego zgłoszenia. Mieszkaniec może wysłać tylko zwykłą wiadomość `message` i nie wybiera autora, roli, czasu ani statusu administracyjnego. Typy administratora: `message`, `progress`, `work_planned`, `work_completed`, `repair_confirmed`, `rejection_explanation`, `information_request`. Opisują treść wypowiedzi i nie zmieniają statusu automatycznie. Formalne odrzucenie z uzasadnieniem oraz formularze pisania wiadomości są osobnymi kolejnymi funkcjami. Niepuste załączniki wymagają późniejszego, autoryzowanego API przesyłania.

Wiadomość aktualizuje czas aktywności zgłoszenia. Łączny zapis wiadomości/statusu, synchronizacja sprawy miejskiej, historia i dziennik z autorem tworzą jedną transakcję; błąd wycofuje wszystkie zmiany. Globalny dziennik zawiera numery i metadane zdarzeń, bez treści wiadomości. Dotychczasowa edycja statusu i ustawienia sprawy miejskiej także dopisują historię zgłoszenia. Migracja 3 zachowuje zgłoszenia, zdjęcia i konta oraz wymaga czytnika schematu 3; zatrzymaj starsze procesy zapisujące przed aktualizacją, a do powrotu do niezgodnego wydania użyj sprawdzonej kopii sprzed aktualizacji. Testy na syntetycznych SQLite/PostgreSQL obejmują uprawnienia, podrobione pola, stronicowanie, równoczesne ponowienia, rollback, zachowanie danych po migracji/restarcie i historię przy szerokościach 320, 390, 768 i 1440 px.

## Zgłoszenia testowe dla asystenta AI

Aby dodać powtarzalny zestaw 150 fikcyjnych zgłoszeń do istniejącej bazy:

```powershell
python dev.py seed-chat-reports
```

Zestaw obejmuje wszystkie 12 skonfigurowanych kategorii domyślnych: 70 zgłoszeń ma status Nowe, 40 W toku, a 40 Rozwiązane. Zawiera 30 grup po cztery powiązane zgłoszenia oraz 30 odrębnych problemów w tych samych kategoriach, aby analiza podobieństwa nie opierała się tylko na kategorii. Opisy dotyczą pilnych zagrożeń, zwykłych napraw i drobnych usterek estetycznych. Daty obejmują około trzech miesięcy; krakowskie adresy i punkty na mapie są ilustracyjne i nie opisują rzeczywistych zdarzeń. Zgłoszenia nie mają zdjęć i zaczynają z domyślnym priorytetem Średni, aby można było ocenić propozycje AI.

Tytuły mają znaczniki od **[TEST AI 001]** do **[TEST AI 150]**. Zgłoszenia należą do pierwszego istniejącego konta mieszkańca. Istniejące zgłoszenia, konta, kategorie i korespondencja miejska pozostają zachowane. Ponowne wykonanie polecenia dodaje tylko brakujące znaczniki i zachowuje zmiany istniejących wpisów testowych, w tym priorytety zapisane przez AI. Definicje zestawu znajdują się w pliku `chat_report_fixtures.py`; utworzenie wpisów jest odnotowywane w dzienniku operacji.

Odśwież aplikację i otwórz **Asystenta AI**. Wybierz **Zaproponuj priorytety** lub wpisz np. „Podsumuj zgłoszenia według kategorii i statusu”, „Które nierozwiązane zgłoszenia stwarzają zagrożenie dla dzieci?” albo „Pokaż podobne nierozwiązane zgłoszenia i zaproponuj priorytety”.

## Polecenia porządkowe dla środowiska deweloperskiego

Uruchom polecenie w katalogu projektu.

| Cel | Polecenie |
| --- | --- |
| Usuń zgłoszenie nr 7 wraz ze zdjęciem | `python dev.py delete-report 7` |
| Usuń wszystkie zgłoszenia wraz ze zdjęciami | `python dev.py delete-all-reports` |
| Usuń wpis nr 12 z dziennika operacji | `python dev.py delete-log-entry 12` |
| Wyczyść dziennik operacji | `python dev.py clear-log` |

Podstaw numer zgłoszenia z panelu obsługi lub numer wpisu z dziennika operacji. Usunięcie zgłoszeń jest zapisywane w dzienniku i zachowuje konta oraz kategorie. Czyszczenie dziennika trwale usuwa wybrane wpisy. Po wykonaniu polecenia odśwież stronę.

## Logowanie

Na stronie logowania wybierz **Utwórz konto**, aby zarejestrować się, podając imię i nazwisko, adres e-mail, hasło i powtórzenie hasła. Nowe hasła muszą mieć 8–128 znaków i zawierać wielką literę, małą literę, cyfrę dziesiętną oraz znak interpunkcyjny lub symbol, np. `%`, `@` lub `!`. Same spacje nie spełniają wymagania znaku specjalnego. Lista aktualizowana podczas wpisywania pokazuje spełnione wymagania, a backend wymusza je również przy pominięciu formularza. Istniejące konta nadal mogą logować się zapisanymi hasłami.

Imię i nazwisko musi mieć 1–100 znaków, a adres e-mail najwyżej 254 znaki. Po wysłaniu rejestracji nowe i istniejące adresy otrzymują ten sam neutralny komunikat, a interfejs wraca do logowania z wpisanym adresem. Wpisz hasło, aby się zalogować; jeśli masz już konto, użyj jego dotychczasowego hasła. Nowe konta zawsze mają rolę mieszkańca i początkowo nie mają zgłoszeń. Po przyjęciu żądania formularz czyści pola haseł i zachowuje bezpośredni link do zgłoszenia do czasu logowania.

Oba pola hasła podczas rejestracji mają niezależne przyciski **Pokaż** / **Ukryj**, obsługiwane myszą, dotykiem i klawiaturą. Hasła są początkowo ukryte; przełączenie między logowaniem a rejestracją czyści je i ponownie ukrywa. Pokazanie hasła zachowuje jego wartość, walidację i autouzupełnianie przez menedżer haseł.

Publiczny endpoint `POST /api/register` przyjmuje `name`, `email` i `password`. Usuwa nadmiarowe odstępy w imieniu i nazwisku oraz normalizuje e-mail do małych liter. Poprawne żądania dla nowego i istniejącego adresu zwracają HTTP 202 z tym samym polem `message`, długością odpowiedzi i polityką pamięci podręcznej, bez tożsamości użytkownika, przekierowania i ciasteczka sesji. Błędne pola zwracają HTTP 400 niezależnie od istnienia adresu. Rejestracja nie zastępuje zapisanych danych logowania/roli ani nie przełącza aktywnej sesji. Pole roli przesłane przez klienta nie nadaje uprawnień administratora.

Każda poprawna rejestracja wykonuje tę samą pracę haszowania PBKDF2 przed decyzją bazy. Sprawdzenie znormalizowanego adresu i zapis korzystają ze wspólnej blokady bazy ze zgłoszenia #13. Zapobiega to równoczesnemu tworzeniu duplikatów z różną wielkością liter i zachowuje dawne konta zapisane z wielkimi literami. Tylko rzeczywiście nowe konto jest tworzone i zapisywane w dzienniku. Zabezpieczenia chronią publiczną odpowiedź rejestracji; logowanie nadal działa dla poprawnych danych i zwraca ogólny błąd dla niepoprawnych. Potwierdzenie własności adresu oraz weryfikacja/ponowne wysyłanie kodów należą do osobnego zgłoszenia #35. Taka weryfikacja jest również potrzebna do zamknięcia pośredniego sprawdzania adresów przez rejestrację, a potem próbę logowania: ta wersja pośrednia nadal tworzy konta umożliwiające logowanie hasłem. Komunikat rejestracji nie deklaruje wysłania e-maila.

Sprawdź rejestrację na komputerze i przy szerokości 320–390 px. Sprawdź widoczność hasła dotykiem, myszą i klawiszami Tab/Enter/Spacja, wymagania i powtórzenie hasła, identyczny komunikat dla nowego/istniejącego adresu, wyczyszczenie haseł po przyjęciu żądania, osobne logowanie, pustą listę zgłoszeń, wylogowanie i ponowne logowanie. Sprawdź zachowanie bezpośredniego linku do zgłoszenia i danych formularza po błędzie, umożliwiające ponowienie. Testy API porównują treść/nagłówki odpowiedzi i pracę haszowania, zachowanie danych logowania/sesji oraz równoczesne próby utworzenia znormalizowanego duplikatu. `docker/verify.py` powtarza kontrolę odpowiedzi i wyścigów przez Nginx z PostgreSQL. Do czasu realizacji #35 endpointy weryfikacji/ponownego wysłania pozostają niedostępne i jednakowo odrzucają anonimowe żądania dla znanych i nieznanych adresów.

Lokalne środowisko deweloperskie tworzy poniższe konta demonstracyjne. Publiczne pliki HTML i JavaScript logowania nie wyświetlają ani nie uzupełniają ich adresów e-mail ani haseł. Pole adresu używa ogólnego przykładu. Usunięcie tych podpowiedzi nie usuwa ani nie wyłącza kont.

| Rola | E-mail | Hasło |
| --- | --- | --- |
| Mieszkaniec | [jan@cityreport.local](mailto:jan@cityreport.local) | CityReport123! |
| Administrator | [anna@cityreport.local](mailto:anna@cityreport.local) | CityReportAdmin123! |

Wpisz dane ręcznie na stronie logowania. Mieszkaniec widzi własne zgłoszenia, a administrator ma dostęp do wszystkich zgłoszeń, korespondencji miejskiej i asystenta AI. Przycisk „Wyloguj się” kończy sesję. Sesja wygasa po 12 godzinach.

Hasła są przechowywane jako skróty PBKDF2, a sesje korzystają z ciasteczek HttpOnly. Przy pierwszym uruchomieniu tej wersji hasła zostaną dodane do istniejących kont demonstracyjnych bez usuwania zgłoszeń. Przed tym uruchomieniem można ustawić własne hasła przez `CITYREPORT_RESIDENT_PASSWORD` i `CITYREPORT_ADMIN_PASSWORD`; późniejsze zmiany tych zmiennych nie nadpisują zapisanych haseł. Przed pierwszą inicjalizacją produkcji ustaw unikalne hasła. Domyślne dane pozostają opisane tutaj wyłącznie na potrzeby lokalnego środowiska deweloperskiego.

## Czat i analiza zdjęć w Gemini

Klucz produkcyjny musi pozostać po stronie serwera w ignorowanym pliku `.env.production`. Po przeglądzie i zatwierdzeniu wpisz go prywatnie w interaktywnym terminalu SSH na serwerze za pomocą poniższego skryptu. Zachowuje hasła bazy i ustawienia wydania, atomowo zapisuje plik z uprawnieniami `0600` i nie restartuje ani nie wdraża kontenerów. Nie przekazuj klucza jako argumentu polecenia ani nie umieszczaj go w plikach frontendu lub GitHub.

```bash
python3 deploy/configure_gemini.py
```

Opcjonalne `--env-file` wskazuje inny prywatny plik środowiska, a `--model` zmienia model. Sama edycja pliku nie aktualizuje działającego kontenera. Po wdrożeniu zatwierdzonego wydania zastosuj konfigurację z jego tagiem SHA, zachowując usługę bazy i wolumen.

```bash
export IMAGE_TAG="$(cat .deployed-image-tag)"
docker compose --project-name cityreport-production --env-file .env.production -f compose.production.yaml up --detach --no-deps --force-recreate --no-build --pull never --wait backend
docker compose --project-name cityreport-production --env-file .env.production -f compose.production.yaml exec -T backend python dev.py check-gemini
docker compose --project-name cityreport-production --env-file .env.production -f compose.production.yaml exec -T backend python dev.py check-gemini-photo
```

Sprawdzenia tekstu i zdjęcia wykonują rzeczywiste żądania Gemini, ale nie tworzą zgłoszeń. Test zdjęcia domyślnie używa poprawnego wbudowanego PNG. Do weryfikacji treści obrazu podaj `--image /ścieżka/do/zdjęcia.jpg` ze zdjęciem dostępnym wewnątrz kontenera backendu. Obraz zostanie przesłany do Gemini. Wskaźnik konfiguracji potwierdza tylko obecność klucza i nie dowodzi poprawności klucza, uprawnień modelu, limitów ani dostępu do sieci.

Administratorzy mogą sprawdzić `GET /api/ai/status`, który zwraca jedynie flagę konfiguracji i model. Nigdy nie zwraca klucza, a mieszkaniec otrzymuje HTTP 403. Pulpit wyświetla ten stan. Błędy analizy zdjęcia pozostają widoczne w formularzu z zachowaniem opisu roboczego i wybranego zdjęcia.

Aktywacja produkcji i rzeczywista weryfikacja dostawcy czekają na prywatne wpisanie klucza po zatwierdzeniu. Automatyczne regresje zdjęć używają atrapy dostawcy i sprawdzają przekazanie obrazu, wygenerowany opis, zapis fotografii oraz obsługę błędów bez kontaktowania się z Google.

Czat administratora, propozycje priorytetów, analiza podobieństw i opisy zdjęć korzystają z jednego modelu Google Gemini. Domyślny model to `gemini-3.5-flash-lite`. Aby wybrać inny model Gemini obsługujący obrazy i odpowiedzi zgodne ze schematem, ustaw `GEMINI_MODEL` przed uruchomieniem CityReport. Backend korzysta z [API Gemini zgodnego z OpenAI](https://ai.google.dev/gemini-api/docs/openai).

Utwórz klucz w [Google AI Studio](https://aistudio.google.com/apikey). Zatrzymaj działający serwer CityReport. W PowerShell wprowadź klucz w ukrytym polu i uruchom backend w tym samym terminalu:

```powershell
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'GEMINI_API_KEY' -AsSecureString)).Password
python app.py
```

Otwórz **Asystent AI** i zapytaj o istniejące zgłoszenie, podając jego numer. Przy odpowiedzi pojawi się nazwa modelu i odnośniki do wymienionych zgłoszeń. Backend wysyła do Google aktualne dane analizowanych zgłoszeń, pytanie i ostatnie wiadomości rozmowy. Gdy brakuje klucza, w czacie pojawia się instrukcja konfiguracji.

Gdy mieszkaniec wybierze **Zaproponuj opis ze zdjęcia** lub wyśle zdjęcie z pustym opisem, backend przesyła zdjęcie do Google Gemini. Przy wysyłaniu zdjęcia z wpisanym opisem aplikacja pomija automatyczną analizę. Zdjęcia i czat korzystają z tych samych ustawień `GEMINI_API_KEY` i `GEMINI_MODEL`.

## Czat administratora

Po zalogowaniu jako administrator otwórz **Asystent AI**. Czat jest ukryty dla mieszkańców, a backend odrzuca ich żądania do `/api/ai/chat` kodem 403 (bez sesji: 401).

Zapytaj „Czego dotyczy zgłoszenie #1?”, podając numer istniejącego zgłoszenia. Gdy odpowiedź zawiera ten numer, pod jej treścią pojawia się odnośnik z tytułem i statusem zgłoszenia. Otwórz szczegóły, a następnie wybierz **← Asystent AI**, aby wrócić do rozmowy.

Przeglądarka wysyła pole `"ui": "a2ui"` do `POST /api/ai/chat`. Każda poprawna odpowiedź zawiera tablicę `a2ui` z kompletnym widokiem z katalogu CityReport (`urn:cityreport:chat:v1`). Backend tworzy odpowiedzi w formacie Markdown, odnośniki do zgłoszeń, mapy zgłoszeń i interaktywne karty zatwierdzania priorytetów na podstawie odpowiedzi modelu i aktualnych danych zgłoszeń. Klienci API mogą pominąć pole `ui`, aby otrzymać tekst lub analizę w dotychczasowym formacie. [Protokół A2UI v0.9.1](https://a2ui.org/specification/v0.9.1-a2ui/)

Wybierz **Pokaż mapę zgłoszeń**, wpisz „Pokaż mapę zgłoszeń” / „Show reports on the map” albo wskaż konkretne zgłoszenia, np. „Pokaż zgłoszenie #1 na mapie”. Asystent zwraca komponent A2UI `ReportMap` z interaktywną mapą i listą zgłoszeń wyświetlanymi od razu wewnątrz rozmowy. Mapa i panel rozmowy mają więcej miejsca w pionie. Karty pod mapą pokazują tytuły, adresy, statusy i priorytety oraz odnośniki do szczegółów; zgłoszenia bez poprawnych współrzędnych trafiają na osobną, widoczną listę. Zgłoszenia o tych samych współrzędnych mają wspólny znacznik z odnośnikami do szczegółów. **Dopasuj widok** obejmuje wszystkie wybrane lokalizacje, a **Mapa miasta** otwiera pełną mapę miasta. Pusta lista i błędy wczytywania kafelków mają osobne komunikaty. Mapa korzysta wyłącznie z zapisanych współrzędnych; asystent nie zgaduje lokalizacji na podstawie adresów. Prośby o mapę pobierają aktualną migawkę bazy bez wywoływania Gemini, więc działają również bez jego klucza API. Nadal wymagają sesji administratora i dostępu do internetu w celu pobrania kafelków OpenStreetMap.

Mapa asystenta dopasowuje wysokość do dostępnego miejsca w przewijanej rozmowie, również gdy nagłówek lub formularz na telefonie zajmują kilka wierszy. Zachowuje minimalną wysokość 340 px i maksymalną 420 px. Przy szerokości 320 px mapa mieści się w rozmowie bez przycinania elementów sterujących, a listy zgłoszeń poniżej nadal można przewijać. Dotychczasowe regresje dla 320/390/1440 px sprawdzające zawieranie mapy, znaczniki, linki w dymkach, nawigację i zwalnianie zasobów pozostają bez zmian.

Klient API może jawnie wysłać `mode: "map"` z polem `message` i opcjonalną listą `report_ids` zawierającą 1–100 unikalnych, dodatnich numerów istniejących zgłoszeń. Bez jawnego wyboru mapa obejmuje wszystkie zgłoszenia, także rozwiązane. Nieznane lub niepoprawne numery zwracają HTTP 400. Bez `ui: "a2ui"` odpowiedź zawiera `answer` i tablicę `map_reports` wyłącznie z polami potrzebnymi do prezentacji mapy. Odpowiedzi mapy mają `mode: "map"` i `model: null`; rozpoczęcie nowej rozmowy zwalnia jej mapy.

Przy każdym pytaniu backend pobiera aktualne zgłoszenia z SQLite i przekazuje modelowi ich numery, tytuły, opisy, adresy, współrzędne, kategorie, zapisane priorytety, statusy i daty. Zdjęcia, skróty haseł i dane sesji nie są częścią kontekstu czatu. Model korzysta z ostatnich sześciu wymian rozmowy, a nowe dane zastępują informacje z wcześniejszych rozmów. Analiza priorytetu jednego zgłoszenia otrzymuje tylko wskazane zgłoszenie.

Możesz użyć gotowych pytań lub wpisać np. „Czego dotyczą nowe zgłoszenia?”, „Co opisano w zgłoszeniu #1?” albo „Które problemy warto obsłużyć najpierw?”. Priorytety AI zatwierdzasz przyciskami **Zapisz wybrane** albo **Zapisz wszystkie**. Przycisk **Nowa rozmowa** czyści historię w przeglądarce. Historia znika też po odświeżeniu strony; zapisane priorytety pozostają w bazie. Niedostępność Gemini jest widoczna w rozmowie i pozwala ponowić pytanie. Cały zestaw opisów musi mieścić się w kontekście wybranego modelu; aplikacja nie pomija zgłoszeń po cichu.

### Analiza priorytetów i podobieństw

Przycisk **Zaproponuj priorytety** używa tego samego endpointu `/api/ai/chat` z polem `mode: "prioritize"`. Domyślnie backend przekazuje aktualne nierozwiązane zgłoszenia; analiza wskazanych numerów obejmuje tylko te zgłoszenia, także rozwiązane. Stosowany jest [JSON Schema w `response_format`](https://ai.google.dev/gemini-api/docs/structured-output). Model zwraca `summary` oraz tablicę `reports` z polami `id`, `priority` (`critical`, `high`, `medium`, `low`) i krótkim polskim `reason`. Backend sprawdza strukturę, długości tekstów, dozwolone priorytety i dokładnie jeden wynik dla każdego przekazanego numeru. Niepełna analiza, duplikaty i wymyślone numery są odrzucane w całości (HTTP 502).

Wyniki są uzupełniane tytułem, kategorią, adresem i statusem z migawki bazy, sortowane od krytycznego do niskiego i wyświetlane jako karty z kolorowymi oznaczeniami. Brakujące dane mają czytelne opisy zastępcze. Teksty AI są wstawiane przez `textContent`. Wybierz **Zapisz wybrane** lub **Zapisz wszystkie**. Serwer przyjmuje wyłącznie numery należące do zweryfikowanej propozycji. Zapis wybranych propozycji używa `/api/ai/priorities/apply-selected` i wymaga jawnej, niepustej listy numerów z zatwierdzonej analizy. Starszy endpoint `/api/ai/priorities/apply` nadal pozwala zapisać wszystkie pozostałe propozycje. Jeśli nie ma zgłoszeń do analizy, model nie jest wywoływany. Analiza bez propozycji nie pokazuje przycisków zapisu. Odznaczenie wszystkich kart wyłącza **Zapisz wybrane**, ale pozostawia dostępne **Zapisz wszystkie**.

Prośby wpisane w rozmowie, np. „Pokaż podobne zgłoszenia i dodaj im priorytety” lub „give me only simular reports and add priorityes for them”, automatycznie uruchamiają tryb `similar` w tym samym endpointcie. Prośby o nadanie priorytetów uruchamiają tryb `prioritize` także bez klikania gotowego pytania. Wyjaśnienia pojęć i zwykłe pytania nadal korzystają ze swobodnej rozmowy. Frontend dobiera karty według trybu zwróconego przez backend.

W trybie podobieństwa model wybiera wyłącznie powiązane nierozwiązane zgłoszenia na podstawie treści opisów. Sama kategoria nie wystarcza. Opisy bez co najmniej dwóch słów liczących po trzy litery są pomijane jako niewystarczające do potwierdzenia podobieństwa. Każdy wynik zawiera własny priorytet, wzajemne odwołania `similar_to` do innych zwróconych wyników i `evidence` — dosłowny fragment opisu sprawdzany przez backend. Backend sprawdza numery zgłoszeń i wzajemność powiązań. Karty pokazują numery powiązanych zgłoszeń i ten fragment. Brak potwierdzonych podobieństw daje pustą listę z wyjaśnieniem. Jest to semantyczna sugestia modelu; sprawdzenie fragmentów potwierdza ich pochodzenie, ale nie zastępuje oceny administratora. Priorytety powiązanych zgłoszeń można zapisać tymi samymi przyciskami zatwierdzania.

Zwykłe pytania i pozostałe gotowe pytania nadal korzystają z odpowiedzi tekstowych, bez wymuszania JSON Schema. Jeśli model opakuje tekst w JSON, backend odczytuje odpowiedź tekstową z tego opakowania. Podstawowy Markdown w zwykłych odpowiedziach (tabele, pogrubienia, kursywa, nagłówki, listy, cytaty, kod i linki) jest wyświetlany przez lokalny renderer DOM bez dodatkowych zależności. Szerokie tabele i kod można przewijać poziomo. Surowy HTML pozostaje tekstem, obrazy nie są ładowane, a linki dopuszczają tylko HTTP, HTTPS i pocztę. Wiadomości użytkownika pozostają zwykłym tekstem. Dane analizy pozostają w historii jako czytelny tekst, więc można o nie dopytać. Błędy połączenia, limitu zapytań i autoryzacji Gemini zwracają polskie komunikaty (HTTP 503) bez treści błędów serwera i kluczy. Wygaśnięcie sesji aplikacji (HTTP 401) kieruje do logowania.

## Weryfikacja

Pełny zestaw regresji obejmuje testy API i jednostkowe Python oraz testy przeglądarkowe. Testy przeglądarkowe uruchamiają aplikację na tymczasowej bazie, z syntetycznymi zdjęciami, atrapą Gemini i atrapą kafelków mapy. Nie używają kont ani danych produkcyjnych oraz rzeczywistego klucza API. Obejmują niezależne trasy administratora przy 320, 390 i 1440 px, historię i odświeżanie, linki po logowaniu, ograniczenia ról, aktywację karty myszą, dotykiem i klawiaturą, niezależne przyciski, sukces i błąd opisu zdjęcia oraz mapy w asystencie ze wspólnymi znacznikami, brakiem lokalizacji, błędami kafelków i zwalnianiem zasobów.

W środowisku Python 3.13 zainstaluj i uruchom testy przeglądarkowe osobno.

```powershell
python -m pip install -r requirements.txt playwright==1.60.0
python -m playwright install chromium
python tests/browser_checks.py
```

CI instaluje również zależności systemowe Chromium. Opcjonalna zmienna `CITYREPORT_SCREENSHOT_DIR` zapisuje zrzuty widoków administratora z syntetycznych danych do przeglądu. `CITYREPORT_BROWSER_ARTIFACTS` zapisuje zrzuty i ślady Playwright z danych testowych; CI udostępnia je po niepowodzeniu testów. Asercje czekają na gotowość interfejsu i zdjęć bez wyłączania Content Security Policy.

Testy uprawnień, aktualności kontekstu i obsługi błędów można uruchomić bez połączenia z modelem. Obejmują m.in. błędny JSON, brakujące wyniki, nieznane numery zgłoszeń, wszystkie priorytety, pustą listę i błędy autoryzacji.

```powershell
python -m unittest discover -s tests -v
```

Sprawdzenie w przeglądarce:

1. Wyślij jako mieszkaniec zgłoszenie z lokalizacją i opcjonalnym zdjęciem. Sprawdź, czy można je otworzyć na mapie w aplikacji.
2. Jako administrator zmień ręcznie priorytet zgłoszenia i odśwież stronę, aby sprawdzić zapis. Zaloguj się jako mieszkaniec. Sprawdź, że karty i szczegóły pokazują status naprawy bez priorytetu, a odpowiedzi API pomijają pola priorytetu.
3. Ustaw klucz Gemini i uruchom `python app.py`. Zaloguj się jako administrator i otwórz **Asystent AI**. Kliknij **Zaproponuj priorytety**. Sprawdź kolejność i uzasadnienia. Przy trzech propozycjach zaznacz tylko pierwszą i trzecią, zapisz wybrane i sprawdź, że druga pozostała bez zmian. Następnie zatwierdź pozostałą propozycję lub użyj **Zapisz wszystkie**.
4. Po analizie zmień jedno z zaznaczonych zgłoszeń. Sprawdź, czy zapis zostaje odrzucony w całości. Następnie zmień tylko odznaczone zgłoszenie i sprawdź, czy można zapisać pozostałe propozycje.
5. Wpisz zwykłe pytanie, np. „Co opisano w zgłoszeniu #1?”, i dopytaj o poprzednią analizę. Odpowiedzi powinny pozostać tekstem.
6. Przy szerokości 390 px sprawdź karty zgłoszeń, dymki na mapie, karty analizy AI i widok korespondencji miejskiej.
7. W formularzu zgłoszenia dodaj zdjęcie i kliknij **Zaproponuj opis ze zdjęcia**. Sprawdź opis zdjęcia z Gemini, a następnie zadaj pytanie w czacie i sprawdź nazwę modelu Gemini przy odpowiedzi.
8. W **Asystent AI** wybierz **Pokaż mapę zgłoszeń** i sprawdź, czy wyższa mapa i listy zgłoszeń pojawiają się automatycznie, bez rozwijania dodatkowych sekcji. Sprawdź mysz, dotyk i klawiaturę, wspólne znaczniki, linki do szczegółów i powrót do rozmowy przy 320, 390 i 1440 px. Poproś o mapę jednego istniejącego numeru zgłoszenia. Sprawdź brak współrzędnych, niedostępne kafelki, pustą bazę i zwolnienie map po **Nowa rozmowa**. Prośby o mapę powinny działać także bez klucza Gemini.
8. Uruchom backend bez klucza Gemini i sprawdź komunikat o konfiguracji. Uruchom go ponownie z kluczem i ponów analizę.
9. Wpisz „give me only simular reports and add priorityes for them”. Wynik powinien zawierać wyłącznie potwierdzone pary lub grupy, priorytet każdego wyniku, powiązane numery i fragmenty opisów. Jeśli opisy nie dostarczają wystarczających dowodów podobieństwa, oczekuj wyjaśnienia i pustej listy.
10. W tabeli **Wszystkie zgłoszenia** sprawdź oba kierunki dla każdego pola sortowania. Zmień status lub priorytet podczas sortowania według tego pola i potwierdź, że aktualizowane jest właściwe zgłoszenie, które trafia na odpowiednie miejsce. Sprawdź kontrolkę sortowania przy szerokości 390 px i upewnij się, że linki zgłoszeń nadal otwierają właściwe szczegóły.
11. Otwórz **Zgłoś problem** i sprawdź, czy lista zawiera skonfigurowane kategorie domyślne, w tym osobne opcje **Droga** i **Chodnik**. Wyślij zgłoszenie w każdej z nich i sprawdź jej nazwę w szczegółach oraz na liście kategorii administratora, która służy tylko do odczytu. Uruchom backend ponownie i upewnij się, że kategorie się nie duplikują, nie ma dawnej opcji **Droga i chodnik**, a migrowane zgłoszenia zachowują identyfikatory i treść.

Zasoby statyczne mają wersjonowane adresy i wymagają ponownej walidacji pamięci podręcznej. Po aktualizacji uruchom ponownie backend i odśwież stronę.

## Scenariusz prezentacji

1. Zaloguj się jako mieszkaniec i wybierz **Zgłoś problem**.
2. Dodaj zdjęcie i lokalizację. Aby sprawdzić propozycję Gemini przed wysłaniem zgłoszenia, wybierz **Zaproponuj opis ze zdjęcia** i w razie potrzeby popraw tekst. Możesz też wpisać własny opis lub wysłać zdjęcie z pustym opisem, aby aplikacja wygenerowała go automatycznie.
3. Otwórz wysłane zgłoszenie na swojej liście i sprawdź stan naprawy.
4. Zaloguj się jako administrator, zmień status naprawy i sprawdź wpis w `audit_log`.
5. Zmień ręcznie priorytet zgłoszenia. Otwórz **Asystent AI**, sprawdź propozycje i zapisz wybrane priorytety. Odśwież stronę i sprawdź zapisane wartości.
6. Utwórz lokalną sprawę miejską i zapisz przykładową odpowiedź służb lub zmianę etapu naprawy.
7. Zaloguj się ponownie jako mieszkaniec. Sprawdź, czy karty i szczegóły zgłoszeń pokazują status naprawy, a odpowiedzi API dla mieszkańca pomijają pola priorytetu.

## Zaimplementowane funkcje

Mieszkańcy wysyłają zgłoszenia i śledzą stan napraw. Administratorzy mają dostęp do wszystkich zgłoszeń, statusów, zapisanych priorytetów, kategorii, map, dziennika operacji i lokalnej korespondencji ze służbami miejskimi. Backend udostępnia endpointy REST i korzysta z relacyjnej bazy SQLite. Gemini proponuje edytowalne opisy zdjęć i obsługuje czat administratora i analizę zgłoszeń.

## Lokalny audyt i zabezpieczenia

Wyniki audytu i pełny wykaz zmienionych plików znajdują się w [AUDIT.md](AUDIT.md). Zmieniono wyłącznie lokalne pliki i izolowane usługi testowe. Zapis do Git i GitHub, wdrożenie produkcji oraz zmiany AWS pozostają pod kontrolą użytkownika.

Opublikowane wersje `cityreport.db` i `projektflow.db` zinwentaryzowano prywatnie w ramach #15. Oba pliki baz usunięto ze śledzonych źródeł; istniejące lokalne kopie robocze pozostają nienaruszone. Czyszczenie historii pozostaje osobnym działaniem właściciela. Inicjalizacja aplikacji i syntetyczne dane z plików źródłowych zastępują potrzebę publikowania tych plików wykonawczych. Zobacz [zabezpieczenia baz i kroki właściciela](SECURITY_DATA.md). Kontrola czystej kopii CI (`python scripts/check_source_tree.py`) odrzuca nazwy baz/kopii, rozpoznawalną zawartość baz ukrytą pod innym rozszerzeniem, typowe skompresowane eksporty oraz lokalny plik koordynacji `codex.md`. Nie odczytuje metadanych Git ani nie zmienia sprawdzanych plików. Ignorowanie pliku nie usuwa istniejącego śledzenia ani dawnych opublikowanych kopii.

W kopii deweloperskiej z prawidłowymi ignorowanymi bazami użyj wyeksportowanego przez właściciela manifestu ścieżek rozdzielonych NUL, opisanego w tej instrukcji, zamiast skanować cały katalog roboczy. `python -m unittest discover -s tests -p test_source_guard.py -v` sprawdza kontrolę na danych syntetycznych. Opcjonalny `.githooks/pre-commit`, włączany przez właściciela, blokuje lokalne commity tych ścieżek; CI niezależnie kontroluje czyste źródła przed instalacją zależności. `codex.md` pozostaje lokalny i jest wykluczony z obrazów Docker oraz kopii walidacyjnych. Prywatne raporty i kopie baz nie mogą trafiać do publikowanych ani śledzonych artefaktów.

Kontekst Docker jawnie wyklucza bazy, pliki pomocnicze, skompresowane kopie i lokalną koordynację również wewnątrz dozwolonych katalogów źródłowych. Przy dostępnym Docker uruchom `python docker/verify_context.py`, aby sprawdzić wykluczenia na syntetycznych plikach; CI wykonuje tę samą kontrolę. Lokalne kopie walidacyjne pomijają te nazwy i `codex.md`, a następnie uruchamiają tę samą kontrolę źródeł. Analiza sygnatur jest ograniczona i nie wykrywa dowolnego kodowania, zaszyfrowanych archiwów ani danych osobowych wpisanych do zwykłego tekstu źródłowego.

Nowe zdjęcia muszą być poprawnymi obrazami JPEG, PNG, WebP lub GIF o rozmiarze do 8 MiB i 25 megapikseli. Pillow sprawdza rzeczywistą zawartość i deklarowany MIME przed zapisem lub przekazaniem do Gemini. Istniejące fotografie i rekordy bazy są zachowywane. Frontend odrzuca nieobsługiwane lub zbyt duże pliki, zachowując opis roboczy. Zgłoszenie wymaga tytułu o długości 1–160 znaków, opisu 1–6000 znaków (albo zdjęcia do wygenerowania opisu przez Gemini), adresu 1–250 znaków i istniejącej kategorii. Nazwy kategorii mają do 80 znaków, a kolory format `#RRGGBB`. Zmiana statusu wymaga istniejącego zgłoszenia i obsługiwanego statusu.

Treść JSON ma limit 12 MiB. Żądania POST przeglądarki z innym Origin są odrzucane, a żądania uwierzytelniane ciasteczkiem nadal wymagają JSON. Ciasteczka produkcyjne mają Secure, HttpOnly i SameSite=Strict; lokalny HTTP pozostaje dostępny. Nginx zachowuje port przekazywanego Host, aby kontrola tego samego źródła działała za Caddy. Nagłówki CSP, ochrony przed osadzaniem i MIME oraz ograniczenia plików statycznych nie ujawniają kluczy. Po żądaniach połączenia bazy są zamykane.

CD akceptuje tylko zakończone sukcesem uruchomienia push z tego samego repozytorium i gałęzi main. Przed publikacją istniejące tagi SHA są porównywane z identyfikatorami przetestowanych obrazów: zgodne są używane ponownie, a konflikt zatrzymuje zadanie. Starsze udane uruchomienie nie może cofnąć pomocniczych tagów main po zmianie main. Pominięcia eksportu obrazów dla innych gałęzi i PR są zamierzone. Dawne błędy brakujących artefaktów należy odróżniać od obecnej konfiguracji wydań wyłącznie z main.

Budowanie kontenerów instaluje dostępne poprawki bezpieczeństwa systemu. Backend używa Pythona 3.13 na Alpine 3.25 i usuwa pip oraz nieużywane narzędzia budowania po instalacji zależności. PostgreSQL pozostaje w głównej wersji 17 z tym samym projektem produkcyjnym, ścieżką danych i tożsamością wolumenu. Świeża ocena z 14 grudnia 2026 nie wykazała znanych podatności systemowych ani Python w trzech obrazach kandydujących; porównawczy backend Debian nadal miał 47 wyników wysokiego poziomu dla 11 ostrzeżeń. Wynik lokalny nie potwierdza aktualizacji produkcji. Zobacz [aktualną ocenę obrazów i weryfikację](IMAGE_SECURITY.md).

CI w GitHub i lokalnie skanuje dokładne identyfikatory przetestowanych obrazów przed eksportem wydania. Trivy 0.77.0, pobrany po sprawdzeniu sumy kontrolnej, kontroluje pakiety systemowe i Python bez pomijania podatności bez poprawki. Wyniki wysokiego/krytycznego poziomu, brak inwentarza, nieaktualna baza, nieoceniona lub niewspierana gałąź Alpine oraz błędy skanera blokują wydanie. Pełne raporty i podsumowanie powiązane z digestami zachowują wszystkie poziomy; artefakty GitHub są przechowywane przez 14 dni. Osobna kontrola pip-audit pozostaje włączona.

Archiwum PostgreSQL odtworzono w osobnej tymczasowej bazie i porównano ze źródłem. Powrót do wcześniejszego SHA zmienia wyłącznie obrazy aplikacji i nie cofa schematu ani danych. Zachowuj zweryfikowane kopie poza serwerem przy użyciu istniejącego magazynu oraz poprzedni SHA. Aktywny wolumen AWS, konfiguracja Caddy, zapora, rzeczywiste dane Gemini i retencja kopii wymagają przeglądu właściciela. Nie używaj poleceń usuwających wolumeny wobec projektu produkcyjnego.

## Pełna lokalna weryfikacja CI

W katalogu projektu uruchom w PowerShell, przy działającym Docker Desktop z kontenerami Linux:

```powershell
powershell -NoProfile -File .\scripts\validate-local-ci.ps1
```

Domyślna weryfikacja tworzy dwa świeże środowiska Ubuntu 24.04. Używa Pythona 3.13.18 i Node.js 24.24.0 przypiętych w `.python-version` i `.node-version`, Playwright 1.60.0 z bezokienkowym Chromium i zależnościami Linux oraz actionlint 1.7.12. CI odczytuje te same pliki wersji SDK. Obraz narzędzi może wykorzystać warstwy budowania; pakiety projektu i przeglądarki są instalowane bez współdzielonego cache w każdym nowym środowisku, a trzy obrazy aplikacji powstają z `--no-cache --pull` w osobnych tymczasowych silnikach Docker.

Skrypt kopiuje tylko dozwolone źródła, bez `.git`, prywatnych plików środowiska, kluczy, istniejących baz, cache Pythona, środowisk wirtualnych i innych lokalnych artefaktów. Sprawdza wzorce poświadczeń i skróty istniejących lokalnych baz SQLite. Silniki testowe mają unikalne izolowane sieci, nie montują hostowego gniazda Docker ani wolumenów aplikacji i nie publikują portów hosta. Docker musi obsługiwać uprzywilejowane kontenery Linux dla tych tymczasowych silników. Polecenie pobiera publiczne narzędzia i zależności oraz zapisuje duże archiwa obrazów i ślady przeglądarki lokalnie; nie wdraża, nie publikuje obrazów ani nie wykonuje operacji Git/GitHub.

Każdy przebieg sprawdza podatności zależności, wszystkie testy Python, składnię JavaScript i Bash, pełny zestaw przypadków przeglądarkowych, workflowy, konfiguracje Compose, wykluczenia kontekstu budowania, świeże obrazy, kontrole stanu oraz integrację PostgreSQL/Nginx. Eksportuje i importuje dokładne archiwum trzech obrazów, sprawdza 48 kombinacji warunków wydania, tożsamość obrazów w formatach klasycznym i OCI oraz tworzy wyłącznie lokalne tagi testowe w formacie SHA. Testowy SHA pochodzi z manifestu źródeł i nie jest przedstawiany jako prawdziwy commit ani opublikowane wydanie.

Pierwsze czyste środowisko wykonuje dodatkowo dziesięć kolejnych pełnych zestawów przeglądarkowych jako osobne procesy Python, bez automatycznych ponowień. Każdy test ma własną tymczasową bazę, serwer i stan dostawcy. Żądania przeglądarki mogą używać tylko serwera testowego i atrap kafelków mapy; odpowiedzi Gemini i wyszukiwania adresów są atrapami. Nieoczekiwany ruch zewnętrzny, błędy JavaScript, nieobsłużone odrzucenia obietnic, wyjątki serwera i niezamknięte połączenia bazy powodują niepowodzenie testów. Interakcje z kartami czekają na fonty i używają zwykłych kontroli gotowości elementów do przewijania, myszy i dotyku, bez wymuszonych kliknięć i obchodzenia CSP.

Diagnostyka zawiera zrzuty, ślady Playwright, JSON konsoli i błędów oraz logi wyłącznie z syntetycznych danych. Osobny test diagnostyki celowo kończy jeden sztuczny przypadek niepowodzeniem i wymaga jego artefaktów oraz pełnego sprzątania; nie jest częścią wymaganych zestawów aplikacji. Rzeczywiste niepowodzenie nadal zatrzymuje weryfikację. Artefakty, zainstalowane wersje zależności, manifest źródeł i znaczniki PASS znajdują się w `.artifacts/local-ci/<run-id>/`. Po błędzie sprawdź logi etapów; nieudane lub przerwane przebiegi nie liczą się jako zaliczone.

`-CleanRuns` i `-BrowserRuns` zmieniają liczbę powtarzanych środowisk i zestawów; domyślne wartości to 2 i 10. `-SnapshotOnly` tworzy tylko oczyszczoną kopię źródeł. Opcje nie pomijają przypadków wewnątrz zwykłego pełnego zestawu przeglądarkowego. Aktualny raport napraw CI jest w [CI_VALIDATION.md](CI_VALIDATION.md).

Weryfikacja z 14 grudnia 2026: oba czyste przebiegi zakończyły się powodzeniem (w każdym 109 testów Python i 12 przeglądarkowych), podobnie jak dziesięć kolejnych dodatkowych zestawów po 12 testów przeglądarkowych. Dokładne wyniki, kontrola zachowania danych i pozostałe ograniczenia weryfikacji są w [CI_VALIDATION.md](CI_VALIDATION.md).

## Dostarczanie poczty

Szyfrowana, trwała kolejka obsługuje ograniczone asynchroniczne SMTP, TLS, ponowienia, deduplikację zdarzeń i odtwarzanie po restarcie. Dostarczanie pozostaje wyłączone do skonfigurowania zatwierdzonego istniejącego/bezpłatnego nadawcy i prywatnych danych; nie zakłada się usługi płatnej. Operator musi podać host SMTP, uprawnionego nadawcę i klucz szyfrowania. [Konfiguracja poczty i zasady kolejki](EMAIL.md) opisują szczegóły. `python dev.py mail-status` pokazuje bezpieczne informacje i liczniki; `python dev.py mail-drain --limit 10` wykonuje ograniczoną partię według konfiguracji. Migracja 8 zachowuje dane. Testy używają wyłącznie syntetycznych odbiorców i atrap transportu.

Nowe konta mieszkańców wymagają potwierdzenia poczty przed logowaniem. Migracja 9 jawnie zachowuje dostęp istniejących kont i sesji. Jednorazowe kody sześciocyfrowe wygasają po 600 sekundach, dopuszczają pięć błędnych prób i 60 sekund odstępu ponowień (`CITYREPORT_VERIFY_TTL`, `CITYREPORT_VERIFY_ATTEMPTS`, `CITYREPORT_VERIFY_COOLDOWN`). Baza przechowuje HMAC powiązany z kontem; poczta jest szyfrowana i usuwana po wysłaniu/wygaśnięciu. Logowanie i rejestracja udostępniają formularz pl/en/uk. Dostarczanie wymaga skonfigurowania SMTP i klucza zgodnie z [EMAIL.md](EMAIL.md).

Odpowiedzi administratora, zmiany statusu, rozwiązania, odrzucenia i prośby o informacje kolejkują jeden zlokalizowany e-mail właściciela. Łączna wiadomość ze statusem ma jeden klucz zdarzenia. Poczta zawiera tytuł/numer, status i uwierzytelniony odnośnik historii z `CITYREPORT_PUBLIC_URL`; nie nadaje dostępu i nie zawiera tokenów sesji. Tytuły HTML są kodowane, a treść prywatnych wiadomości pozostaje w aplikacji. Obowiązuje język, potwierdzenie konta i preferencja powiadomień, gdy jest skonfigurowana. Wycofana transakcja niczego nie kolejkuje. Przed aktywacją SMTP ustaw zaufany publiczny adres HTTPS.

Odtwarzanie operatorskie rekonstruuje utrwalone powiadomienie poleceniem `python dev.py mail-requeue-event --event 123 --key recovery-1`; ten sam klucz nie tworzy duplikatu. Szczegóły: [EMAIL.md](EMAIL.md).

Wydanie wymaga zaufanego adresu HTTPS `CITYREPORT_PUBLIC_URL`: strona logowania, backend `/api/ready` i granica sesji anonimowej muszą działać przed zmianą znacznika sukcesu. `/health` oznacza tylko działanie Nginx. Trzy obrazy SHA i wspólna kopia bazy/załączników są sprawdzane przed wymianą. Błąd zatrzymuje zapis i dopuszcza tylko zgodny poprzedni obraz z zachowaną konfiguracją Compose; nigdy nie odtwarza automatycznie bazy i nie usuwa woluminów. Wynik i wycofanie zapisuje `.deploy-audit.log`. Zobacz [procedury odtwarzania](RECOVERY.md).

Wdrożenie zapisuje prywatny atomowy rejestr etapów/wyników, blokuje ponowienia błędnych SHA i udostępnia opcjonalną jednorazową procedurę odtwarzania po starcie. Odtwarzanie korzysta z poprzedniego zgodnego wydania aplikacji pod tą samą blokadą serwera. Jawne ponowienia operatorskie, retencję i instalację opisuje [RECOVERY.md](RECOVERY.md); usługa startowa nie jest instalowana automatycznie.

Obecna polityka grupuje lokalne kontrole po pakietach funkcji: `powershell -NoProfile -File scripts/validate-local-ci.ps1` domyślnie wykonuje jeden czysty przebieg i jeden pełny zestaw przeglądarkowy. Dodaj `-BrowserRuns 1`, aby wykonać dwa pełne przebiegi wymagane w CI. CI wymaga także przypiętego lintowania workflow, kontroli mediów FFmpeg, nowych obrazów/PostgreSQL i importu/tożsamości archiwum. Historyczne liczby testów opisują datowane migawki, nie aktualny backlog. Zobacz [CI_VALIDATION.md](CI_VALIDATION.md).

Wygląd obsługuje tryb jasny, ciemny i systemowy na ekranie logowania i po uwierzytelnieniu. Migracja 10 przechowuje zweryfikowaną preferencję konta; lokalna kopia enum jest stosowana przed stylami przez blokujący skrypt zgodny z CSP. Preferencja konta ma pierwszeństwo przed ustawieniem gościa; tryb systemowy reaguje na zmiany systemu. Semantyczne tokeny obejmują elementy aplikacji, podglądy i kontrolki map, zachowując media użytkownika. Preferencje korzystają z własnych endpointów `/api/preferences` i `/api/preferences/theme`. Kontrola przeglądarkowa i kontrastu należy do końcowej grupy interfejsu.

Zmiana hasła wymaga potwierdzonego zalogowanego konta i obecnego lokalnego hasła. `/api/account/password` sprawdza politykę 8-128 znaków, odrzuca identyfikatory celu, atomowo zmienia skrót, unieważnia stare sesje i odnawia bieżące ciasteczko sesji. Błędne potwierdzenie nie zmienia danych ani sesji. Limit IP/konta wynosi domyślnie pięć prób/minutę (`CITYREPORT_RATE_SECURITY`). Zlokalizowane kontrolki są dostępne z paska konta i ustawień. Konto wyłącznie zewnętrzne nie może utworzyć hasła na podstawie samego adresu e-mail; reset hasła pocztą nie należy do tej funkcji.

Pięć niezależnych opcji poczty domyślnie jest włączonych: odpowiedzi, statusy, rozwiązania, odrzucenia i prośby o informacje. Migracja 11 wymaga czytnika 11, aby starszy zapis nie ignorował rezygnacji. Częściowe aktualizacje Boolean przez `/api/preferences/report-emails` dotyczą tylko uwierzytelnionego konta. Kolejność dla zdarzeń łączonych: informacje, rozwiązanie, odrzucenie, status, odpowiedź; jedna klasa jest oceniana przy kolejkowaniu. Zmiany dotyczą przyszłych zdarzeń, a wcześniejsza kolejka zachowuje uprawnienie do wysłania. Poczta weryfikacji/bezpieczeństwa pomija opcjonalne przełączniki. Zlokalizowane kontrolki zachowują zmiany po błędzie zapisu.

Osobna trasa `#/settings` jest dostępna w nawigacji obu ról i obsługuje odnośniki bezpośrednie, odświeżanie i historię przeglądarki. Własny endpoint `/api/account` ujawnia tylko istniejącą nazwę/e-mail/rolę, potwierdzenie i dostępność lokalnego hasła. Ustawienia składają API hasła, pięciu opcji poczty, wyglądu i języka oraz wylogowanie po stronie serwera. Rozmowy i stan filtrów pozostają w Moich zgłoszeniach. Nie są zbierane adres, data urodzenia ani telefon.

Logowanie Google i jawne łączenie korzystają z serwerowego kodu autoryzacji, state/nonce, PKCE oraz kontroli podpisu/wystawcy/odbiorcy/czasu. Osobne pięciominutowe ciasteczko Lax wiąże przeglądarkę z callbackiem; zwykłe sesje pozostają Strict. Kolizja e-maila wymaga logowania hasłem i jawnego ponownego potwierdzenia połączenia. Zgodność adresu nie nadpisuje tożsamości/hasła/roli. Wymagane są prywatne dane klienta i niezależny klucz OAuth; konfiguracja rzeczywistego dostawcy pozostaje do wykonania. Zobacz [GOOGLE_AUTH.md](GOOGLE_AUTH.md). Pierwotne żądanie passkeys z issue 3 pozostaje w [FOLLOW_UPS.md](FOLLOW_UPS.md) i nie jest uznawane za ukończone.

[ACCESSIBILITY.md](ACCESSIBILITY.md) opisuje automatyczną macierz języków, motywów i szerokości ekranu oraz oczekujące kontrole czytników ekranu i urządzeń fizycznych. Starsze panele i kolory statusów używają aktywnej palety; przyciski mobilne mają minimalną wysokość 44 pikseli.
Wymagania autoryzacji przed wydaniem i wymagane zestawy testów opisuje [RELEASE_SECURITY.md](RELEASE_SECURITY.md). Kontrole operacyjne pozostają oczekujące do czasu zebrania dowodów dla konkretnego wydania.
[PERFORMANCE.md](PERFORMANCE.md) opisuje ograniczone strony zgłoszeń, kontrolę zmian podczas stronicowania, globalne zapytania pulpitu i wyszukiwania, limity kontekstu AI, pamięci Dockera oraz pomiary na syntetycznej bazie PostgreSQL. Zapisana treść zgłoszeń pozostaje bez zmian.
[PASSWORD_RECOVERY.md](PASSWORD_RECOVERY.md) opisuje odzyskiwanie hasła przez e-mail z ekranu logowania. Token ma 256 bitów, jest jednorazowy i wygasa po 15 minutach. Wiadomości są szyfrowane w kolejce. Odpowiedź na żądanie nie ujawnia istnienia konta. Limit IP i adresu e-mail wynosi domyślnie 5 żądań na minutę (`CITYREPORT_RATE_RECOVERY`). Reset unieważnia wszystkie sesje. Migracja 14 dodaje tabelę bez zmiany istniejących kont.

Ponowna rejestracja istniejącego niepotwierdzonego konta wysyła kod po upływie limitu ponowienia i zachowuje dotychczasowe hasło. Błędy zdjęć i wysyłania pozostają widoczne w formularzu jako alerty. Worker PostgreSQL nie wysyła powtórnego BEGIN. Zachowaj `CITYREPORT_MAIL_KEY` i ustaw zaufany `CITYREPORT_PUBLIC_URL`. Udane przebiegi CI dla `prod` zachowują archiwa przetestowanych obrazów. CD pozostaje bez zmian i nie wdraża zmian z `prod` automatycznie.

Callback Google używa strony zakończenia bez tokenów, aby nawigacja wewnątrz witryny wysłała ciasteczko sesji Strict. Logowanie i łączenie wymagają dokładnego skonfigurowanego adresu powrotnego; localhost i 127.0.0.1 mają oddzielne ciasteczka. Bezpieczna diagnostyka zapisuje wyłącznie dozwolone etapy i wyniki. Kontrola czasu wystawienia i początku ważności dopuszcza dwie sekundy różnicy zegarów; wygaśnięcie pozostaje ścisłe. Nowa zweryfikowana tożsamość Google tworzy zweryfikowane konto mieszkańca bez lokalnego hasła i kodu e-mail. Zbieżność adresu e-mail wymaga jawnego łączenia po uwierzytelnieniu hasłem. Szczegóły: [GOOGLE_AUTH.md](GOOGLE_AUTH.md).
