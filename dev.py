"""Local development commands for CityReport."""

import argparse
import base64
import mimetypes
import os
import sqlite3
import sys
from pathlib import Path
from contextlib import closing

import app
import chat_report_fixtures
import database
import json


def main(argv=None):
    parser = argparse.ArgumentParser(description="Polecenia deweloperskie CityReport")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check-gemini", help="Sprawdź połączenie z Gemini bez wysyłania zgłoszeń")
    photo_check = commands.add_parser("check-gemini-photo", help="Sprawdź analizę zdjęcia przez Gemini bez zapisu zgłoszenia")
    photo_check.add_argument("--image", type=Path, help="Zdjęcie do wysłania do Gemini; bez opcji używany jest testowy PNG")
    commands.add_parser("seed-chat-reports", help="Dodaj 150 fikcyjnych zgłoszeń do testowania asystenta AI")
    commands.add_parser('db-status', help='Sprawdź wersje i zgodność migracji bez zmieniania danych')
    commands.add_parser('db-migrate', help='Zastosuj migracje transakcyjnie, bez usuwania istniejących danych')
    commands.add_parser('mail-status',help='Show delivery configuration and outbox counts without message contents')
    drain=commands.add_parser('mail-drain',help='Run a bounded delivery batch using the configured transport')
    drain.add_argument('--limit',type=int,default=10)
    requeue=commands.add_parser('mail-requeue-event',help='Rebuild a committed report notification with an explicit recovery key')
    requeue.add_argument('--event',type=int,required=True)
    requeue.add_argument('--key',required=True)
    cleanup=commands.add_parser('attachments-cleanup',help='Usuń wygasłe pliki tymczasowe i osierocone załączniki')
    cleanup.add_argument('--limit',type=int,default=100)
    single = commands.add_parser("delete-report", help="Usuń jedno zgłoszenie wraz ze zdjęciem")
    single.add_argument("id", type=int, help="Numer zgłoszenia z panelu obsługi")
    commands.add_parser("delete-all-reports", help="Trwale usuń wszystkie zgłoszenia wraz ze zdjęciami")
    entry = commands.add_parser("delete-log-entry", help="Usuń jeden wpis z dziennika operacji")
    entry.add_argument("id", type=int, help="Numer wpisu z dziennika operacji")
    commands.add_parser("clear-log", help="Trwale usuń wszystkie wpisy z dziennika operacji")
    args = parser.parse_args(argv)
    if args.command in ("check-gemini", "check-gemini-photo"):
        try:
            if args.command == "check-gemini-photo":
                if args.image:
                    mime = mimetypes.guess_type(args.image.name)[0] or ""
                    if not mime.startswith("image/"):
                        raise ValueError("Wybierz plik zdjęcia.")
                    image = "data:" + mime + ";base64," + base64.b64encode(args.image.read_bytes()).decode()
                else:
                    image = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNoaGgAAAMEAYFL09IQAAAAAElFTkSuQmCC"
                app.describe_photo(image)
            else:
                app.gemini_chat([{"role": "user", "content": "Reply with OK."}])
        except (RuntimeError, ValueError, OSError) as error:
            print(error, file=sys.stderr)
            return 1
        print("Gemini API: połączenie działa.")
        return 0
    if hasattr(args, "id") and not 1 <= args.id <= 2**63 - 1:
        parser.error("Podaj poprawny dodatni identyfikator.")
    if not os.getenv("DATABASE_URL") and not app.DB_PATH.is_file():
        print("Brak bazy CityReport. Uruchom aplikację poleceniem python app.py.", file=sys.stderr)
        return 1

    try:
        if args.command=='mail-requeue-event':
            import report_notifications,re
            if not 1<=args.event<=2**63-1 or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',args.key):
                parser.error('Supply a positive event ID and a 1..64 character recovery key.')
            with closing(app.db()) as connection,connection:
                event=connection.execute('SELECT report_id,related_event_id FROM report_events WHERE id=?',(args.event,)).fetchone()
                if event is None:raise ValueError('Committed report event not found.')
                queued=report_notifications.enqueue_event(connection,event['report_id'],event['related_event_id'] or args.event,recovery_key=args.key)
                if queued is None:raise ValueError('Notification is not eligible or mail transport is disabled.')
            print(json.dumps({'queued':True}));return 0
        if args.command=='mail-status':
            print(json.dumps(app.mail_delivery.status(app.db)));return 0
        if args.command=='mail-drain':
            print(json.dumps(app.mail_delivery.run_batch(app.db,limit=args.limit)));return 0
        if args.command=='attachments-cleanup':
            print(json.dumps({'removed':app.attachment_storage().cleanup(app.db,limit=args.limit)}))
            return 0
        if args.command == 'db-migrate':
            state = app.init_db()
            print(json.dumps({key:state[key] for key in ('version','supported_version','minimum_reader','applied')}))
            return 0
        if args.command == 'db-status':
            with closing(app.db()) as connection:
                state = database.migration_status(connection, app.migration_registry())
            print(json.dumps(state))
            return 0
        with closing(app.db()) as connection, connection:
            if args.command == "seed-chat-reports":
                connection.execute("BEGIN IMMEDIATE")
                count = chat_report_fixtures.seed(connection, app.now())
                message = f"Dodano zgłoszenia testowe AI ({count})." if count else "Wszystkie 150 zgłoszeń testowych AI już istnieje."
                if count:
                    database.write_audit(connection, 'system.fixtures_created', context={'report_count': count})
            elif args.command == "delete-all-reports":
                count = connection.execute("DELETE FROM reports").rowcount
                message = f"Usunięto zgłoszenia ({count})." if count else "Lista zgłoszeń jest już pusta."
                if count:
                    database.write_audit(connection, 'system.reports_deleted', context={'report_count': count})
            elif args.command == "delete-report":
                if not connection.execute("DELETE FROM reports WHERE id=?", (args.id,)).rowcount:
                    print(f"Nie znaleziono zgłoszenia #{args.id}.", file=sys.stderr)
                    return 1
                message = f"Usunięto zgłoszenie #{args.id}."
                database.write_audit(connection, 'system.reports_deleted', args.id, context={'report_count': 1})
            elif args.command == "delete-log-entry":
                if not connection.execute("DELETE FROM audit_log WHERE id=?", (args.id,)).rowcount:
                    print(f"Nie znaleziono wpisu #{args.id}.", file=sys.stderr)
                    return 1
                message = f"Usunięto wpis #{args.id} z dziennika operacji."
            elif args.command == "clear-log":
                count = connection.execute("DELETE FROM audit_log").rowcount
                message = f"Usunięto wpisy z dziennika operacji ({count})." if count else "Dziennik operacji jest już pusty."
    except (sqlite3.Error, ValueError, database.MigrationError) as error:
        print(f"Nie udało się wykonać polecenia ({error}).", file=sys.stderr)
        return 1
    print(message)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
