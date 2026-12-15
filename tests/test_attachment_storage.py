"""Synthetic private blobs: capacity, failure, cleanup and restore contracts."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing,redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
import attachment_store as storage
import database


class AttachmentStorageTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        patches=(patch.dict(os.environ,{'DATABASE_URL':''}),patch.object(app,'DB_PATH',self.root/'fixture.db'))
        for item in patches:item.start();self.addCleanup(item.stop)
        app.init_db();self.clock=[100]
        self.store=storage.Store(self.root/'private',user_quota=1000,app_quota=2000,min_free=100,
                                 max_file=1000,ttl=10,free_space=lambda:10000,clock=lambda:self.clock[0])
        self.resident={'id':2,'role':'Mieszkaniec'};self.admin={'id':1,'role':'Administrator'}

    def stage(self,data=b'synthetic attachment',user=None,report_id=1,**kwargs):
        def validate(path,name,media):
            self.assertEqual(path.read_bytes(),data);self.assertEqual(media,'text/plain')
        return self.store.stage(app.db,user or self.resident,report_id,io.BytesIO(data),len(data),'fixture.txt','text/plain',validator=validate,**kwargs)

    def message(self,connection,user=None):
        return database.add_report_message(connection,1,user or self.resident,{'body':'Synthetic reply','request_id':str(uuid.uuid4())})['id']

    def archive(self,manifest):
        result=io.BytesIO()
        with tarfile.open(fileobj=result,mode='w',format=tarfile.USTAR_FORMAT) as archive:
            for entry in manifest['files']:
                raw=(self.store.root/entry['path']).read_bytes()
                member=tarfile.TarInfo(entry['path']);member.size=len(raw);archive.addfile(member,io.BytesIO(raw))
        return result.getvalue()

    def test_quota_reservations_are_atomic_across_users_and_connections(self):
        self.store.app_quota=100;self.store.user_quota=100
        def reserve(user):
            try:
                with closing(app.db()) as connection,connection:
                    return self.store.reserve(connection,user,1,80,'fixture.txt','text/plain')
            except storage.StorageError as error:return error.status
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(reserve,(self.resident,self.admin)))
        self.assertEqual(sum(isinstance(item,str) for item in results),1);self.assertIn(507,results)
        self.assertEqual(app.rows('SELECT SUM(size) total FROM attachments')[0]['total'],80)
        self.clock[0]=111;self.assertEqual(self.store.cleanup(app.db),1)
        self.assertIsInstance(reserve(self.resident),str)

    def test_low_disk_filename_and_stream_failures_leave_no_files_or_reserved_quota(self):
        self.store.free_space=lambda:110
        with self.assertRaises(storage.StorageError):self.stage()
        self.store.free_space=lambda:10000
        for name in ('../escape.txt','folder/file.txt','bad\\file.txt','bad\nname.txt','..',' .. '):
            with closing(app.db()) as connection,connection:
                with self.assertRaises(storage.StorageError):self.store.reserve(connection,self.resident,1,4,name,'text/plain')
        for raw,length in ((b'abc',4),(b'abcd',3)):
            with self.assertRaises(storage.StorageError):
                self.store.stage(app.db,self.resident,1,io.BytesIO(raw),length,'a.txt','text/plain',validator=lambda *args:None)
        with patch.object(storage.os,'replace',side_effect=OSError('synthetic write failure')):
            with self.assertRaises(storage.StorageError):self.stage()
        self.assertEqual(app.rows('SELECT * FROM attachments'),[])
        self.assertEqual(list((self.store.root/'staging').iterdir()),[]);self.assertEqual(list((self.store.root/'objects').iterdir()),[])

    def test_stream_reads_are_bounded_and_content_validation_runs_before_publication(self):
        class Reader(io.BytesIO):
            def read(inner,count=-1):
                self.assertGreaterEqual(count,0);self.assertLessEqual(count,storage.CHUNK);return super().read(count)
        data=b'x'*200000;self.store.user_quota=self.store.app_quota=self.store.max_file=len(data)+100
        self.store.free_space=lambda:10000000
        row=self.store.stage(app.db,self.resident,1,Reader(data),len(data),'large.txt','text/plain',validator=lambda path,*args:self.assertEqual(path.stat().st_size,len(data)))
        self.assertEqual(row['sha256'],hashlib.sha256(data).hexdigest());self.assertEqual(row['status'],'staged')
        with self.store.open(row['id']) as source:self.assertEqual(source.read(),data)
        def reject(*args):raise storage.StorageError('Rejected content.')
        self.store.user_quota=self.store.app_quota=len(data)*2
        with self.assertRaises(storage.StorageError):self.store.stage(app.db,self.resident,1,io.BytesIO(b'bad'),3,'bad.txt','text/plain',validator=reject)
        self.assertEqual(len(app.rows('SELECT * FROM attachments')),1)

    def test_linking_rolls_back_with_message_and_cleanup_cannot_delete_linked_files(self):
        first=self.stage();second=self.stage(b'other')
        with self.assertRaises(RuntimeError):
            with closing(app.db()) as connection,connection:
                event=self.message(connection);self.store.link(connection,[first['id']],self.resident,1,event)
                raise RuntimeError('Synthetic combined failure')
        self.assertEqual(self.store.metadata(app.db,first['id'])['status'],'staged')
        with closing(app.db()) as connection,connection:
            event=self.message(connection);self.store.link(connection,[first['id']],self.resident,1,event)
        self.clock[0]=111
        self.assertEqual(self.store.cleanup(app.db,limit=1),1)
        self.assertTrue(self.store.path('objects',first['id']).is_file())
        self.assertFalse(self.store.path('objects',second['id']).exists())
        self.assertEqual(self.store.cleanup(app.db),0)
        with closing(app.db()) as connection,connection:connection.execute('DELETE FROM reports WHERE id=1')
        self.assertEqual(self.store.cleanup(app.db),1);self.assertFalse(self.store.path('objects',first['id']).exists())

    def test_link_owner_report_message_and_aggregate_bounds_are_enforced(self):
        row=self.stage()
        with closing(app.db()) as connection,connection:
            event=self.message(connection,self.admin)
            with self.assertRaises(storage.StorageError):self.store.link(connection,[row['id']],self.admin,1,event)
        with closing(app.db()) as connection,connection:
            event=self.message(connection)
            with self.assertRaises(storage.StorageError):self.store.link(connection,[row['id']],self.resident,2,event)
            with self.assertRaises(storage.StorageError):self.store.link(connection,[row['id'],row['id']],self.resident,1,event)
            with self.assertRaises(storage.StorageError):self.store.link(connection,[{}],self.resident,1,event)
            with self.assertRaises(storage.StorageError):self.store.link(connection,[row['id']],self.resident,1,event,max_total=1)
        self.assertEqual(self.store.metadata(app.db,row['id'])['status'],'staged')
        with closing(app.db()) as connection,connection:
            connection.execute('UPDATE attachments SET owner_id=NULL WHERE id=?',(row['id'],))
            event=self.message(connection)
            with self.assertRaises(storage.StorageError):self.store.link(connection,[row['id']],self.resident,1,event)

    @unittest.skipIf(os.name=='nt','POSIX private modes and link protection')
    def test_permissions_symlinks_and_opaque_paths_are_safe(self):
        row=self.stage();path=self.store.path('objects',row['id'])
        self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
        self.assertEqual(stat.S_IMODE(self.store.root.stat().st_mode),0o700)
        outside=self.root/'outside';outside.write_bytes(b'preserved')
        path.unlink();path.symlink_to(outside)
        with self.assertRaises((storage.StorageError,OSError)):self.store.open(row['id'])
        self.assertEqual(outside.read_bytes(),b'preserved')
        with self.assertRaises(storage.StorageError):self.store.path('objects','../outside')
        linked=self.root/'linked';linked.symlink_to(self.store.root,target_is_directory=True)
        with self.assertRaises(storage.StorageError):storage.Store(linked)

    def test_offline_database_and_files_restore_reproduces_metadata_and_checksums(self):
        row=self.stage()
        with closing(app.db()) as connection,connection:
            event=self.message(connection);self.store.link(connection,[row['id']],self.resident,1,event)
        with closing(app.db()) as connection:
            manifest=self.store.manifest(connection)
            backup=self.root/'restored.db'
            with closing(sqlite3.connect(backup)) as target:connection.backup(target)
        raw=self.archive(manifest);self.assertEqual(self.store.archive(io.BytesIO(raw),manifest),1)
        restored=storage.Store(self.root/'restored-files',min_free=0,free_space=lambda:1000000,max_file=1000)
        manifest_path=self.root/'manifest.json';manifest_path.write_text(json.dumps(manifest),encoding='utf-8')
        with patch.object(app,'DB_PATH',backup),patch.object(app,'attachment_storage',return_value=restored),patch.object(sys,'stdin',SimpleNamespace(buffer=io.BytesIO(raw))),redirect_stdout(io.StringIO()):
            self.assertEqual(storage.main(['restore-files','--offline','--manifest',str(manifest_path)]),0)
        with restored.open(row['id']) as source:self.assertEqual(hashlib.sha256(source.read()).hexdigest(),row['sha256'])
        with closing(sqlite3.connect(backup)) as connection:
            connection.row_factory=sqlite3.Row
            self.assertEqual(restored.manifest(connection),manifest)
        with self.assertRaises(storage.StorageError):restored.archive(io.BytesIO(raw),manifest,restore=True)

    def test_archive_rejects_tampering_links_traversal_and_huge_extension_headers(self):
        self.stage();
        with closing(app.db()) as connection:manifest=self.store.manifest(connection)
        raw=bytearray(self.archive(manifest));raw[512]^=1
        with self.assertRaises(storage.StorageError):self.store.archive(io.BytesIO(raw),manifest)
        for name,kind,size in (('../outside',tarfile.REGTYPE,0),('objects/link',tarfile.SYMTYPE,0),('huge',tarfile.XHDTYPE,10**9)):
            member=tarfile.TarInfo(name);member.type=kind;member.size=size
            header=member.tobuf(format=tarfile.USTAR_FORMAT)
            class Reader(io.BytesIO):
                def read(inner,count=-1):
                    self.assertLessEqual(count,storage.CHUNK);return super().read(count)
            with self.assertRaises(storage.StorageError):self.store.archive(Reader(header),manifest)
        self.assertFalse((self.root/'outside').exists())


if __name__=='__main__':unittest.main()
