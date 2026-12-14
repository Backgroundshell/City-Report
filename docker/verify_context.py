"""Verify secret exclusions with synthetic files; never inspect repository metadata."""
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile


def main():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='cityreport-context-') as directory:
        temporary = Path(directory)
        context = temporary / 'context'
        context.mkdir()
        shutil.copyfile(root / '.dockerignore', context / '.dockerignore')
        (context / 'Dockerfile').write_text('FROM scratch\nCOPY . /\n')
        files = {'app.py':'# synthetic source', 'static/index.html':'fixture', 'docker/nginx.conf':'fixture',
                 '.env.production':'synthetic', 'static/.env':'synthetic', 'static/server.key':'synthetic',
                 'docker/.aws/credentials':'synthetic', 'docker/private.pem':'synthetic',
                 'cityreport.db':'synthetic', 'static/snapshot.db':'synthetic',
                 'docker/snapshot.sqlite3':'synthetic', 'static/backup.dump':'synthetic',
                 'static/snapshot.db-journal':'synthetic', 'docker/archive.db.gz':'synthetic',
                 'static/snapshot.sqlite3-wal':'synthetic', 'static/private.backup':'synthetic',
                 'docker/backup.bak':'synthetic', 'docker/backup.sql.gz':'synthetic',
                 'static/codex.md':'synthetic', 'docker/CODEX.md':'synthetic', 'CODEX.md':'synthetic'}
        for name, value in files.items():
            path = context / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value)
        target = temporary / 'context.tar'
        subprocess.run(['docker','build','--quiet','--output','type=tar,dest='+str(target),str(context)],
                       check=True, capture_output=True)
        with tarfile.open(target) as archive:
            names = archive.getnames()
        assert 'app.py' in names and 'static/index.html' in names
        assert not (set(files) - {'app.py','static/index.html','docker/nginx.conf'}) & set(names)
        assert 'docker/nginx.conf' in names
    print('PASS synthetic build context excludes environment files, private keys, databases and backups.')


if __name__ == '__main__':
    main()
