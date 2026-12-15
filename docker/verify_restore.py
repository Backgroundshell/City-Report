"""Coordinated synthetic PostgreSQL/files restore drill; rejects production projects."""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
import uuid


def main():
    project=os.environ.get('COMPOSE_PROJECT_NAME','')
    if not re.fullmatch(r'cityreport-ci(?:-[a-z0-9-]+)?',project):
        raise ValueError('Restore drills require an explicitly isolated cityreport-ci project.')
    compose=['docker','compose']
    identity=subprocess.check_output([*compose,'ps','--quiet','database'],text=True).strip()
    if not identity:raise ValueError('Synthetic database container is missing.')
    label=subprocess.check_output(['docker','inspect','--format','{{index .Config.Labels "com.docker.compose.project"}}',identity],text=True).strip()
    if label!=project:raise ValueError('Database container does not belong to the isolated project.')
    clone='restore_fixture_'+uuid.uuid4().hex
    def run(*args,**kwargs):return subprocess.run([*compose,*args],check=True,**kwargs)
    def python(source):run('run','--rm','--no-deps','-T','--entrypoint','python','backend','-B','-',input=source.encode())
    run('stop','--timeout','30','backend')
    try:
        python('''import app,database,io,uuid
from contextlib import closing
user={'id':2,'role':'Mieszkaniec'};store=app.attachment_storage();raw=b'synthetic restore attachment'
item=store.stage(app.db,user,1,io.BytesIO(raw),len(raw),'restore.txt','text/plain',validator=lambda *args:None)
with closing(app.db()) as connection,connection:
    connection.execute('UPDATE reports SET photo_data=? WHERE id=1',('data:image/png;base64,c3ludGhldGlj',))
    message=database.add_report_message(connection,1,user,{'body':'Synthetic restore conversation','request_id':str(uuid.uuid4())})
    store.link(connection,[item['id']],user,1,message['id'])
''')
        with tempfile.TemporaryDirectory(prefix='cityreport-restore-') as folder:
            archive=Path(folder)/'synthetic.dump'
            with archive.open('wb') as output:run('exec','-T','database','pg_dump','-U','cityreport','-d','cityreport','-Fc',stdout=output)
            if not archive.stat().st_size:raise ValueError('Empty synthetic backup.')
            run('exec','-T','database','createdb','-U','cityreport',clone)
            with archive.open('rb') as source:run('exec','-T','database','pg_restore','-U','cityreport','--exit-on-error','--no-owner','-d',clone,stdin=source)
        python('''import app,database,hashlib,io,json,os,re,tarfile,tempfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit
url=urlsplit(os.environ['DATABASE_URL']);clone=urlunsplit(url._replace(path='''+repr('/'+clone)+'''))
def snapshot(connection):
    tables=[row['table_name'] for row in connection.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY table_name")]
    assert all(re.fullmatch('[a-z_]+',name) for name in tables)
    result={name:sorted(json.dumps(dict(row),sort_keys=True,default=str) for row in connection.execute('SELECT * FROM '+name)) for name in tables}
    result['sequences']=[dict(row) for row in connection.execute("SELECT sequencename,last_value FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename")]
    return result
with closing(app.db()) as original,closing(database.Connection(clone)) as restored:
    assert snapshot(original)==snapshot(restored),'Restored rows, credentials, sessions, photos, history or sequences differ'
    state=database.migration_status(restored,app.migration_registry());assert not state['pending']
    source=app.attachment_storage();manifest=source.manifest(original);payload=io.BytesIO()
    with tarfile.open(fileobj=payload,mode='w',format=tarfile.USTAR_FORMAT) as archive:
        for item in manifest['files']:
            data=(source.root/item['path']).read_bytes();entry=tarfile.TarInfo(item['path']);entry.size=len(data);archive.addfile(entry,io.BytesIO(data))
    with tempfile.TemporaryDirectory(prefix='restored-files-') as folder:
        import attachment_store
        target=attachment_store.Store(Path(folder)/'files',min_free=0)
        target.archive(io.BytesIO(payload.getvalue()),manifest,restore=True)
        assert target.manifest(restored)==manifest
print('PASS coordinated custom-format PostgreSQL/files restore: every table, sequence, password/session, photo, history, migration and attachment hash')
''')
    finally:
        # A generated database in this checked synthetic container only.
        subprocess.run([*compose,'exec','-T','database','dropdb','-U','cityreport','--if-exists',clone],check=True)
        run('up','--detach','--no-deps','--no-build','--wait','--wait-timeout','90','backend')


if __name__=='__main__':main()
