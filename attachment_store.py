"""Private opaque blobs, transactional quota reservations and offline backups."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import time
import uuid

import database
import validation

CHUNK = 64 * 1024
MEDIA = ('image/jpeg','image/png','image/webp','video/mp4','video/webm','video/quicktime',
         'application/pdf','text/plain','application/vnd.openxmlformats-officedocument.wordprocessingml.document')


class StorageError(ValueError):
    def __init__(self,message,status=400):
        super().__init__(message);self.status=status


def migrate(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS attachment_capacity(
        id INTEGER PRIMARY KEY CHECK(id=1),generation INTEGER NOT NULL DEFAULT 0)''')
    connection.execute('INSERT INTO attachment_capacity(id,generation) VALUES(1,0) ON CONFLICT(id) DO NOTHING')
    connection.execute('''CREATE TABLE IF NOT EXISTS attachments(
        id TEXT PRIMARY KEY,owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        owner_ref INTEGER NOT NULL,report_id INTEGER REFERENCES reports(id) ON DELETE SET NULL,
        message_id INTEGER REFERENCES report_events(id) ON DELETE SET NULL,
        filename TEXT NOT NULL,media_type TEXT NOT NULL,size INTEGER NOT NULL CHECK(size>0),
        sha256 TEXT,status TEXT NOT NULL CHECK(status IN ('reserved','staged','linked','deleting')),
        created_at INTEGER NOT NULL,expires_at INTEGER NOT NULL)''')
    connection.execute('CREATE INDEX IF NOT EXISTS attachment_owner ON attachments(owner_ref,status)')
    connection.execute('CREATE INDEX IF NOT EXISTS attachment_report ON attachments(report_id,message_id)')
    connection.execute('CREATE INDEX IF NOT EXISTS attachment_expiry ON attachments(status,expires_at)')


def _plain_directory(path):
    """Reject symlinks/junctions before resolving a configured private directory."""
    path=Path(os.path.abspath(path))
    for candidate in (path,*path.parents):
        try:info=candidate.lstat()
        except FileNotFoundError:continue
        if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:
            raise StorageError('Attachment paths cannot contain links.',503)
    return path


def _key(value):
    if not isinstance(value,str) or not re.fullmatch('[0-9a-f]{32}',value):
        raise StorageError('Attachment not found.',404)
    return value


class Store:
    def __init__(self,root,*,user_quota=256*1024**2,app_quota=4*1024**3,
                 min_free=10*1024**3,ttl=3600,max_file=100_000_000,max_user_files=1000,
                 max_files=20000,free_space=None,clock=time.time):
        values=(user_quota,app_quota,ttl,max_file,max_user_files,max_files)
        if any(type(value) is not int or value<=0 for value in values) or type(min_free) is not int or min_free<0:
            raise ValueError('Attachment limits must be positive integers; disk reserve may be zero for fixtures.')
        self.root=_plain_directory(root)
        for directory in (self.root,self.root/'objects',self.root/'staging'):
            _plain_directory(directory).mkdir(parents=True,exist_ok=True,mode=0o700)
            if not directory.is_dir():raise StorageError('Private attachment directory is unavailable.',503)
            if os.name!='nt':directory.chmod(0o700)
        self.user_quota,self.app_quota,self.min_free=user_quota,app_quota,min_free
        self.ttl,self.max_file,self.max_user_files,self.max_files=ttl,max_file,max_user_files,max_files
        self.free_space=free_space or (lambda:shutil.disk_usage(self.root).free)
        self.clock=clock

    def path(self,area,key):
        if area not in ('objects','staging'):raise ValueError('Invalid private storage area.')
        _plain_directory(self.root/area)
        return self.root/area/(_key(key)+('.part' if area=='staging' else ''))

    def _lock(self,connection):
        if not connection.in_transaction:connection.execute('BEGIN IMMEDIATE')
        connection.execute('UPDATE attachment_capacity SET generation=generation+1 WHERE id=1')

    def reserve(self,connection,user,report_id,size,filename,media_type):
        if type(size) is not int or not 1<=size<=self.max_file:
            raise StorageError('Attachment exceeds the file limit.',413)
        if not isinstance(filename,str) or not 1<=len(filename.strip())<=255 or filename.strip() in ('.','..') or any(char in '/\\' or ord(char)<32 or ord(char)==127 for char in filename):
            raise StorageError('Choose a valid attachment filename.')
        if media_type not in MEDIA:raise StorageError('Unsupported attachment media type.')
        if user.get('role') not in ('Administrator','Mieszkaniec'):raise StorageError('Authentication is required for attachments.',403)
        validation.identifier(user['id'])
        self._lock(connection)
        if report_id is not None:database.authorized_report(connection,report_id,user)
        total=connection.execute('SELECT COALESCE(SUM(size),0) bytes,COUNT(*) files FROM attachments').fetchone()
        own=connection.execute('SELECT COALESCE(SUM(size),0) bytes,COUNT(*) files FROM attachments WHERE owner_ref=?',(user['id'],)).fetchone()
        pending=connection.execute("SELECT COALESCE(SUM(size),0) FROM attachments WHERE status='reserved'").fetchone()[0]
        if total['bytes']+size>self.app_quota or own['bytes']+size>self.user_quota or total['files']>=self.max_files or own['files']>=self.max_user_files:
            raise StorageError('Attachment quota is full. Existing files are preserved.',507)
        if self.free_space()<self.min_free+pending+size:
            raise StorageError('Insufficient reserved disk space for this upload.',507)
        key=uuid.uuid4().hex;now=int(self.clock())
        connection.execute('''INSERT INTO attachments(id,owner_id,owner_ref,report_id,filename,media_type,
            size,status,created_at,expires_at) VALUES(?,?,?,?,?,?,?,'reserved',?,?)''',
            (key,user['id'],user['id'],report_id,filename.strip(),media_type,size,now,now+self.ttl))
        return key

    def _remove(self,area,key):
        # unlink removes a link itself, never a link's target. Parent links are denied.
        try:self.path(area,key).unlink()
        except FileNotFoundError:pass

    def stage(self,connect,user,report_id,stream,size,filename,media_type,*,validator):
        if not callable(validator):raise ValueError('A content validator is required.')
        with closing(connect()) as connection,connection:
            key=self.reserve(connection,user,report_id,size,filename,media_type)
        published=False
        digest=hashlib.sha256()
        try:
            path=self.path('staging',key)
            descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
            with os.fdopen(descriptor,'wb') as output:
                remaining=size;checked=0
                while remaining:
                    chunk=stream.read(min(CHUNK,remaining))
                    if not isinstance(chunk,bytes) or not chunk or len(chunk)>min(CHUNK,remaining):
                        raise StorageError('The upload length does not match the declared size.')
                    output.write(chunk);digest.update(chunk);remaining-=len(chunk);checked+=len(chunk)
                    if checked>=4*1024**2:
                        if self.free_space()<self.min_free:raise StorageError('Disk reserve reached; upload cancelled.',507)
                        checked=0
                if stream.read(1):raise StorageError('The upload length does not match the declared size.')
                output.flush();os.fsync(output.fileno())
            validator(path,filename,media_type)
            if self.free_space()<self.min_free:raise StorageError('Disk reserve reached; upload cancelled.',507)
            checksum=digest.hexdigest()
            with closing(connect()) as connection,connection:
                self._lock(connection)
                row=connection.execute('SELECT status,expires_at FROM attachments WHERE id=?',(key,)).fetchone()
                if row is None or row['status']!='reserved' or row['expires_at']<=int(self.clock()):
                    raise StorageError('The upload reservation expired. Please retry.',409)
                target=self.path('objects',key)
                if target.exists() or target.is_symlink():raise StorageError('Private storage collision.',503)
                os.replace(path,target);published=True
                self._sync_directory(target.parent)
                connection.execute("UPDATE attachments SET status='staged',sha256=?,expires_at=? WHERE id=?",
                                   (checksum,int(self.clock())+self.ttl,key))
            return self.metadata(connect,key)
        except Exception as error:
            if published:
                # A lost COMMIT response must not delete a successfully staged blob.
                try:
                    saved=self.metadata(connect,key)
                    if saved['status'] in ('staged','linked') and saved['sha256']==digest.hexdigest():return saved
                except StorageError as confirmation:
                    if confirmation.status!=404:raise
                except Exception:
                    raise StorageError('Storage confirmation unavailable; reserved data is retained for recovery.',503) from None
                self._remove('objects',key)
            self._remove('staging',key)
            with closing(connect()) as connection,connection:
                self._lock(connection)
                connection.execute("DELETE FROM attachments WHERE id=? AND status='reserved'",(key,))
            if isinstance(error,(StorageError,database.HistoryError)):raise
            raise StorageError('Unable to store this attachment safely.',503) from error

    @staticmethod
    def _sync_directory(path):
        if os.name!='nt':
            descriptor=os.open(path,os.O_RDONLY|getattr(os,'O_DIRECTORY',0)|getattr(os,'O_NOFOLLOW',0))
            try:os.fsync(descriptor)
            finally:os.close(descriptor)

    def metadata(self,connect,key):
        with closing(connect()) as connection:
            row=connection.execute('SELECT * FROM attachments WHERE id=?',(_key(key),)).fetchone()
        if row is None:raise StorageError('Attachment not found.',404)
        return dict(row)

    def link(self,connection,keys,user,report_id,message_id,*,max_total=150_000_000):
        if not isinstance(keys,list) or not all(isinstance(key,str) for key in keys) or len(keys)>10 or len(set(keys))!=len(keys):
            raise StorageError('Choose up to ten distinct attachments.')
        database.authorized_report(connection,report_id,user,lock=True)
        self._lock(connection)
        message=connection.execute('SELECT report_id,actor_ref,event_type FROM report_events WHERE id=?',(message_id,)).fetchone()
        if message is None or message['report_id']!=report_id or message['actor_ref']!=user['id'] or message['event_type'] not in ('created','message'):
            raise StorageError('Attachment message not found.',404)
        rows=[]
        for key in keys:
            row=connection.execute('SELECT * FROM attachments WHERE id=?',(_key(key),)).fetchone()
            if row is None or row['owner_ref']!=user['id'] or row['owner_id']!=user['id'] or row['report_id'] not in (None,report_id):raise StorageError('Attachment not found.',404)
            if row['status']=='linked' and row['message_id']==message_id:rows.append(row);continue
            if row['status']!='staged' or row['expires_at']<=int(self.clock()):raise StorageError('Attachment staging expired.',409)
            rows.append(row)
        if sum(row['size'] for row in rows)>max_total:raise StorageError('Attachments exceed the message limit.',413)
        for row in rows:
            connection.execute("UPDATE attachments SET status='linked',report_id=?,message_id=?,expires_at=0 WHERE id=?",
                               (report_id,message_id,row['id']))

    def cleanup(self,connect,*,limit=100):
        if type(limit) is not int or not 1<=limit<=100:raise ValueError('Cleanup limit must be 1..100.')
        with closing(connect()) as connection,connection:
            self._lock(connection)
            rows=connection.execute('''SELECT id FROM attachments WHERE status='deleting'
                OR (status IN ('reserved','staged') AND (expires_at<=? OR owner_id IS NULL))
                OR (status='linked' AND (report_id IS NULL OR message_id IS NULL))
                ORDER BY expires_at,id LIMIT ?''',(int(self.clock()),limit)).fetchall()
            for row in rows:connection.execute("UPDATE attachments SET status='deleting' WHERE id=?",(row['id'],))
        removed=0
        for row in rows:
            try:
                self._remove('staging',row['id']);self._remove('objects',row['id'])
            except OSError:continue
            with closing(connect()) as connection,connection:
                self._lock(connection)
                removed+=connection.execute("DELETE FROM attachments WHERE id=? AND status='deleting'",(row['id'],)).rowcount
        return removed

    def open(self,key):
        path=self.path('objects',key);info=path.lstat()
        if not stat.S_ISREG(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:raise StorageError('Attachment is unavailable.',404)
        descriptor=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0))
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            os.close(descriptor);raise StorageError('Attachment is unavailable.',404)
        return os.fdopen(descriptor,'rb')

    def manifest(self,connection):
        """Offline inventory paired with a full database dump and file archive."""
        exists=connection.execute('PRAGMA table_info(attachments)').fetchall()
        rows=[dict(row) for row in connection.execute('SELECT * FROM attachments ORDER BY id')] if exists else []
        metadata={row['id']:row for row in rows};files=[]
        for area in ('objects','staging'):
            for path in sorted((self.root/area).iterdir()):
                name=path.name;key=name[:-5] if area=='staging' and name.endswith('.part') else name
                _key(key);info=path.lstat()
                if not stat.S_ISREG(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:raise StorageError('Backup refuses storage links.',503)
                if info.st_size>self.max_file:raise StorageError('Backup file exceeds storage bounds.',503)
                digest=hashlib.sha256()
                descriptor=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0))
                with os.fdopen(descriptor,'rb') as source:
                    while chunk:=source.read(CHUNK):digest.update(chunk)
                files.append({'path':area+'/'+name,'size':info.st_size,'sha256':digest.hexdigest()})
                if len(files)>self.max_files*2:raise StorageError('Backup inventory exceeds storage bounds.',503)
        by_path={row['path']:row for row in files}
        for key,row in metadata.items():
            if row['status'] in ('linked','staged'):
                found=by_path.get('objects/'+key)
                if found is None or found['size']!=row['size'] or found['sha256']!=row['sha256']:
                    raise StorageError('Attachment metadata/file checksum mismatch; backup refused.',503)
        return {'version':1,'metadata':rows,'files':files}

    def archive(self,stream,manifest,*,restore=False):
        """Validate every streamed member; never use extract/extractall."""
        if manifest.get('version')!=1 or not isinstance(manifest.get('files'),list):raise StorageError('Invalid backup manifest.')
        expected={row['path']:row for row in manifest['files']}
        if len(expected)!=len(manifest['files']) or len(expected)>self.max_files*2:raise StorageError('Invalid backup file inventory.')
        if restore and any(any((self.root/area).iterdir()) for area in ('objects','staging')):
            raise StorageError('Restore requires empty attachment directories.',409)
        for name,row in expected.items():
            if not isinstance(name,str) or name.count('/')!=1:raise StorageError('Invalid backup member path.')
            area,filename=name.split('/',1);key=filename[:-5] if area=='staging' and filename.endswith('.part') else filename
            if self.path(area,key).name!=filename:raise StorageError('Invalid backup member path.')
            if type(row.get('size')) is not int or not 0<=row['size']<=self.max_file or not re.fullmatch('[0-9a-f]{64}',str(row.get('sha256',''))):
                raise StorageError('Invalid backup member metadata.')
        total=sum(row['size'] for row in expected.values())
        if restore and self.free_space()<total+self.min_free:raise StorageError('Insufficient restore disk reserve.',507)
        seen=set();directories=set()
        def exact(length):
            parts=[]
            while length:
                value=stream.read(length)
                if not value:raise StorageError('Truncated backup archive.')
                parts.append(value);length-=len(value)
            return b''.join(parts)
        # Accept the short opaque paths our uncompressed USTAR backup emits.
        # Reject extensions before reading their bodies, including huge PAX/GNU
        # headers; no archive field can trigger an unbounded allocation.
        for _ in range(len(expected)+4):
            header=exact(512)
            if header==bytes(512):
                if exact(512)!=bytes(512):raise StorageError('Invalid archive ending.')
                padding=0
                while value:=stream.read(CHUNK):
                    padding+=len(value)
                    if padding>1024**2 or any(value):raise StorageError('Unexpected trailing archive content.')
                break
            try:
                checksum=int(header[148:156].strip(b'\0 '),8)
                size=int(header[124:136].strip(b'\0 '),8)
                name=header[:100].split(b'\0',1)[0].decode('ascii')
                prefix=header[345:500].split(b'\0',1)[0].decode('ascii')
            except (ValueError,UnicodeError):raise StorageError('Invalid archive header.') from None
            if sum(header[:148])+8*32+sum(header[156:])!=checksum or header[257:263] not in (b'ustar\0',b'ustar '):
                raise StorageError('Invalid archive header checksum or format.')
            if prefix:name=prefix+'/'+name
            name=name.removeprefix('./').rstrip('/')
            kind=header[156:157]
            if kind==b'5' and name in ('','.','objects','staging') and size==0:
                if name in directories:raise StorageError('Duplicate archive directory.')
                directories.add(name);continue
            if kind not in (b'0',b'\0') or name not in expected or name in seen:raise StorageError('Unsafe or unexpected backup member.')
            row=expected[name]
            if size!=row['size']:raise StorageError('Invalid backup member length.')
            area,filename=name.split('/',1);key=filename[:-5] if area=='staging' else filename
            path=self.path(area,key);digest=hashlib.sha256();remaining=size;output=None
            if restore:output=os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600),'wb')
            try:
                while remaining:
                    chunk=exact(min(CHUNK,remaining));digest.update(chunk);remaining-=len(chunk)
                    if output:output.write(chunk)
                if digest.hexdigest()!=row['sha256']:raise StorageError('Backup checksum mismatch.')
                if any(exact((-size)%512)):raise StorageError('Invalid archive member padding.')
                if output:output.flush();os.fsync(output.fileno())
            finally:
                if output:output.close()
            seen.add(name)
        else:raise StorageError('Backup member count exceeds the manifest.')
        if seen!=set(expected):raise StorageError('Backup archive is incomplete.')
        return len(seen)


def main(argv=None):
    parser=argparse.ArgumentParser(description='Offline attachment backup/restore verification')
    parser.add_argument('command',choices=('preflight','manifest','verify-archive','restore-files'))
    parser.add_argument('--offline',action='store_true',required=True,help='All application writers must be stopped')
    parser.add_argument('--manifest',type=Path)
    args=parser.parse_args(argv)
    import app
    store=app.attachment_storage()
    if args.command=='preflight':
        with closing(app.db()) as connection:
            database_bytes=connection.execute('SELECT pg_database_size(current_database())').fetchone()[0] if getattr(connection,'dialect','sqlite')=='postgresql' else app.DB_PATH.stat().st_size
        file_bytes=0;count=0
        for area in ('objects','staging'):
            for path in (store.root/area).iterdir():
                info=path.lstat();count+=1
                if not stat.S_ISREG(info.st_mode) or info.st_size>store.max_file or count>store.max_files*2:raise StorageError('Unsafe backup inventory.',503)
                file_bytes+=info.st_size
        estimate=max(1024**3,2*database_bytes)+file_bytes
        if store.free_space()<estimate+store.min_free:raise StorageError('Insufficient disk reserve for a coordinated backup.',507)
        print(json.dumps({'estimated_backup_bytes':estimate,'reserved_free_bytes':store.min_free}))
        return 0
    if args.command=='manifest':
        with closing(app.db()) as connection:print(json.dumps(store.manifest(connection),sort_keys=True))
        return 0
    if args.manifest is None:parser.error('--manifest is required')
    manifest=json.loads(args.manifest.read_text(encoding='utf-8'))
    if args.command=='restore-files':
        with closing(app.db()) as connection:
            metadata=[dict(row) for row in connection.execute('SELECT * FROM attachments ORDER BY id')]
            if metadata!=manifest['metadata']:
                raise StorageError('Restore the matching database backup before attachment files.')
    count=store.archive(sys.stdin.buffer,manifest,restore=args.command=='restore-files')
    print('PASS attachment archive:',count,'files')
    return 0


if __name__=='__main__':raise SystemExit(main())
