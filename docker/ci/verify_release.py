"""Validate release conditions and Docker archive compatibility entirely locally."""
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile


def archive_identities(path,expected_tags):
    with tarfile.open(path) as archive:
        manifest=json.load(archive.extractfile('manifest.json'))
        actual={tag for item in manifest for tag in item.get('RepoTags',[])}
        assert actual==expected_tags,(actual,expected_tags)
        configs={tag:'sha256:'+hashlib.sha256(archive.extractfile(item['Config']).read()).hexdigest()
                 for item in manifest for tag in item.get('RepoTags',[])}
        roots={}
        if 'index.json' in archive.getnames():
            for descriptor in json.load(archive.extractfile('index.json'))['manifests']:
                reference=descriptor.get('annotations',{}).get('io.containerd.image.name','')
                tag=reference.removeprefix('docker.io/library/')
                if tag in expected_tags:
                    digest=descriptor['digest']
                    blob=archive.extractfile('blobs/'+digest.replace(':','/')).read()
                    assert 'sha256:'+hashlib.sha256(blob).hexdigest()==digest
                    roots[tag]=digest
    return configs,roots


def verify_identity(info,tag,configs,roots):
    if info.get('Descriptor'):
        assert info['Id']==info['Descriptor']['digest']==roots[tag]
    else:
        assert info['Id']==configs[tag]


def main():
    archive_path, sha = Path(sys.argv[1]), sys.argv[2]
    if not re.fullmatch('[0-9a-f]{40}',sha):
        raise ValueError('Validation SHA must be 40 lowercase hex digits.')
    workflow = Path('.github/workflows/cd.yml').read_text()
    conditions = [workflow.split(f'  {job}:\n',1)[1].split('    if: >-\n',1)[1]
                  .split('    runs-on:',1)[0].strip().replace('&&','and') for job in ('publish','deploy')]
    assert '    needs: publish\n' in workflow
    variables = ['github.event.workflow_run.conclusion','github.event.workflow_run.event',
                 'github.event.workflow_run.head_branch','github.event.workflow_run.head_repository.full_name','github.repository']
    for conclusion in ('success','failure','cancelled','skipped'):
        for event in ('push','pull_request','workflow_dispatch'):
            for branch in ('main','prod'):
                for owner in ('local/CityReport','fork/CityReport'):
                    values = (conclusion,event,branch,owner,'local/CityReport')
                    expected=conclusion=='success' and event=='push' and branch=='main' and owner=='local/CityReport'
                    for condition in conditions:
                        expression=condition
                        for variable,value in zip(variables,values):
                            expression=expression.replace(variable,repr(value))
                        expression=' '.join(expression.split())
                        tree=ast.parse(expression,mode='eval')
                        if any(not isinstance(node,(ast.Expression,ast.BoolOp,ast.And,ast.Or,ast.Compare,ast.Eq,ast.Constant)) for node in ast.walk(tree)):
                            raise ValueError('Unsupported release policy expression.')
                        assert bool(eval(compile(tree,'release-policy','eval'),{'__builtins__':{}})) == expected
    ci=Path('.github/workflows/ci.yml').read_text()
    assert ci.count("if: github.event_name == 'push' && (github.ref == 'refs/heads/main' || github.ref == 'refs/heads/prod')") == 1
    assert 'docker-images-${{ github.sha }}' in ci
    assert 'docker-images-${{ github.event.workflow_run.head_sha }}' in workflow
    assert 'run-id: ${{ github.event.workflow_run.id }}' in workflow
    expected_tags={f'cityreport-ci-{service}:latest' for service in ('frontend','backend','database')}
    configs,roots=archive_identities(archive_path,expected_tags)
    if '--inspect' in sys.argv:
        for service in ('frontend','backend','database'):
            original=f'cityreport-ci-{service}:latest'
            info=json.loads(subprocess.check_output(['docker','image','inspect',original],text=True))[0]
            verify_identity(info,original,configs,roots)
            tag=f'local.cityreport.invalid/city-report-{service}:sha-{sha}'
            subprocess.run(['docker','image','tag',original,tag],check=True)
            tagged=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',tag],text=True).strip()
            assert tagged==info['Id']
    print('PASS 48 release policy cases, three image archive entries and SHA naming/import identity; no publication performed.')


if __name__=='__main__':
    main()
