"""Database/source safeguards use synthetic files and never invoke Git."""
import bz2
from contextlib import closing, redirect_stderr, redirect_stdout
import gzip
import hashlib
import importlib.util
import io
import lzma
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import zipfile

MODULE = Path(__file__).resolve().parents[1] / 'scripts/check_source_tree.py'
SPEC = importlib.util.spec_from_file_location('cityreport_source_guard', MODULE)
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)


class SourceGuardTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_database_names_sidecars_and_archives_are_rejected_case_insensitively(self):
        names = ('cityreport.db','projektflow.db','nested/SNAPSHOT.SQLITE3','data.sqlite','data.db-wal',
                 'data.db-shm','data.db-journal','data.sqlite3-journal','data.sqlite-wal','backup.dump',
                 'backup.dump.gz','backup.db.tar.gz','backup.sqlite3.zip','backup.BAK','backup.backup',
                 'backup.sql.gz','backup.sql.bz2','backup.sql.xz','backup.sql.zip','backup.db.20261214')
        for name in names:
            with self.subTest(name=name):
                self.write(name,b'fixture')
                self.assertEqual(len(guard.check_paths(self.root,[name])),1)

    def test_synthetic_source_migrations_and_assets_are_allowed(self):
        files = {'app.py':b"PHOTO = b'SQLite format 3\\x00'\n",
                 'fixtures.py':b"REPORTS = [{'title': 'Synthetic report'}]\n",
                 'migrations/001_schema.sql':b'CREATE TABLE statuses(id TEXT);\nINSERT INTO statuses VALUES(\'new\');\n',
                 'static/image.png':b'\x89PNG\r\n\x1a\n',
                 'README.md':b'# Backup guide\n\n```sql\n-- PostgreSQL database dump\n```\n'}
        for name, content in files.items():
            self.write(name,content)
        self.assertEqual(guard.check_paths(self.root,files),[])

    def test_real_sqlite_header_is_detected_after_renaming_without_modifying_data(self):
        path = self.root/'renamed.png'
        with closing(sqlite3.connect(path)) as connection,connection:
            connection.execute('CREATE TABLE example(value TEXT)')
            connection.execute('INSERT INTO example VALUES(?)',('PRIVATE SYNTHETIC CONTENT',))
        before = hashlib.sha256(path.read_bytes()).digest()
        error = io.StringIO()
        with redirect_stderr(error):
            self.assertEqual(guard.main(['--root',str(self.root)]),1)
        self.assertNotIn('PRIVATE SYNTHETIC CONTENT',error.getvalue())
        self.assertIn('SQLite database content',error.getvalue())
        self.assertEqual(hashlib.sha256(path.read_bytes()).digest(),before)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),['renamed.png'])

    def test_postgresql_custom_dump_and_sqlite_wal_signatures_are_detected(self):
        for index, content in enumerate((b'PGDMP\x01\x0f',b'\x37\x7f\x06\x82fixture',b'\x37\x7f\x06\x83fixture')):
            name=f'opaque-{index}.bin'
            self.write(name,content)
            self.assertEqual(len(guard.check_paths(self.root,[name])),1)

    def test_dump_headers_are_rejected_but_handwritten_sql_is_allowed(self):
        for index, header in enumerate((b'--\n-- PostgreSQL database dump\n--\n',b'-- MySQL dump 10.13\n',
                                        b'-- MariaDB dump\n',b'-- SQLite database dump\n',
                                        b'PRAGMA foreign_keys=OFF;\nBEGIN TRANSACTION;\nCREATE TABLE x(a);\nINSERT INTO x VALUES(1);')):
            name=f'export-{index}.sql';self.write(name,header)
            self.assertEqual(len(guard.check_paths(self.root,[name])),1)
        self.write('migration.sql',b'-- Handwritten migration\nCREATE TABLE example(value TEXT);')
        self.assertEqual(guard.check_paths(self.root,['migration.sql']),[])

    def test_gzip_bzip_and_xz_compressed_database_content_is_detected(self):
        for index, compress in enumerate((gzip.compress,bz2.compress,lzma.compress)):
            name=f'opaque-{index}.bin'
            self.write(name,compress(b'SQLite format 3\x00'+b'\0'*1024))
            self.assertEqual(len(guard.check_paths(self.root,[name])),1)

    def test_compressed_inspection_does_not_expand_a_large_payload(self):
        path=self.write('source.gz',gzip.compress(b'Safe synthetic text\n'*500000))
        self.assertEqual(guard.check_paths(self.root,[path.name]),[])

    def test_zip_member_database_name_and_renamed_database_are_rejected(self):
        for index, (member, content) in enumerate((('nested/snapshot.db',b'fixture'),('asset.bin',b'PGDMPfixture'))):
            path=self.root/f'archive-{index}.zip'
            with zipfile.ZipFile(path,'w') as archive:
                archive.writestr(member,content)
            self.assertEqual(len(guard.check_paths(self.root,[path.name])),1)
        with zipfile.ZipFile(self.root/'safe.zip','w') as archive:
            archive.writestr('license.txt','Synthetic license')
        self.assertEqual(guard.check_paths(self.root,['safe.zip']),[])

    def test_uninspectable_and_nested_archives_fail_closed(self):
        self.write('corrupt.zip',b'PK\x03\x04broken')
        self.assertEqual(len(guard.check_paths(self.root,['corrupt.zip'])),1)
        with zipfile.ZipFile(self.root/'nested.zip','w') as archive:
            archive.writestr('inner.zip',b'PK\x05\x06'+b'\0'*18)
        self.assertEqual(len(guard.check_paths(self.root,['nested.zip'])),1)
        with zipfile.ZipFile(self.root/'many.zip','w') as archive:
            for index in range(guard.MAX_ARCHIVE_ENTRIES+1):
                archive.writestr(str(index),'fixture')
        self.assertEqual(len(guard.check_paths(self.root,['many.zip'])),1)

    def test_ignored_looking_source_paths_are_still_inspected(self):
        self.write('.artifacts/forced.db',b'fixture')
        self.write('backups/forced.dump',b'fixture')
        findings=guard.check_paths(self.root,guard.checkout_paths(self.root))
        self.assertEqual(len(findings),2)

    def test_codex_coordination_files_cannot_enter_source_at_any_depth_or_case(self):
        for name in ('codex.md','CODEX.md','docs/CoDeX.Md'):
            self.write(name,b'Local coordination fixture')
            findings=guard.check_paths(self.root,[name])
            self.assertEqual(len(findings),1)
            self.assertIn('coordination',findings[0][1])

    def test_checkout_scan_skips_git_metadata_without_reading_it(self):
        self.write('.git/metadata.db',b'fixture')
        self.write('app.py',b'# synthetic source')
        self.assertEqual(list(guard.checkout_paths(self.root)),['app.py'])
        self.assertEqual(guard.check_paths(self.root,guard.checkout_paths(self.root)),[])

    def test_path_manifest_does_not_scan_untracked_runtime_files_or_invoke_git(self):
        self.write('app.py',b'# synthetic source')
        self.write('local-data.db',b'fixture')
        manifest=self.write('paths.bin',b'app.py\0')
        with patch('subprocess.run',side_effect=AssertionError('Git/process invocation is forbidden')), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(guard.main(['--root',str(self.root),'--paths-file',str(manifest)]),0)
        manifest.write_bytes(b'app.py\0local-data.db\0')
        with redirect_stderr(io.StringIO()):
            self.assertEqual(guard.main(['--root',str(self.root),'--paths-file',str(manifest)]),1)

    def test_path_manifest_requires_raw_utf8_nul_terminated_records(self):
        for content in (b'app.py\n','app.py\0'.encode('utf-16')):
            manifest=self.write('paths.bin',content)
            with redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as result:
                guard.main(['--root',str(self.root),'--paths-file',str(manifest)])
            self.assertEqual(result.exception.code,2)

    def test_unsafe_missing_and_reserved_source_paths_are_rejected(self):
        for name in ('../outside.txt','/outside.txt','C:/outside.txt','missing.txt','.git/config'):
            with self.subTest(name=name):
                self.assertEqual(len(guard.check_paths(self.root,[name])),1)

    @unittest.skipIf(__import__('os').name == 'nt','Symlink creation requires special Windows privileges; Linux CI covers this case.')
    def test_symlinks_are_reported_without_following_them(self):
        self.write('private/value.db',b'fixture')
        (self.root/'linked').symlink_to(self.root/'private',target_is_directory=True)
        findings=guard.check_paths(self.root,guard.checkout_paths(self.root))
        self.assertTrue(any(name=='linked' for name,_ in findings))
        self.assertTrue(any(name=='private/value.db' for name,_ in findings))
