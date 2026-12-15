"""Private atomic release ledger. Call only while holding the server deploy lock."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import shutil
import tempfile
import time

TAG=re.compile(r'sha-[0-9a-f]{40}')
TERMINAL={'succeeded','failed','rolled-back','rollback-blocked','rollback-failed','interrupted-recovered'}


def load(root):
    path=root/'.deploy-state.json'
    if path.is_symlink():raise ValueError('Deployment ledger must not be a symlink.')
    if not path.exists():return {'version':1,'failed':[],'history':[]}
    if path.stat().st_size>131072:raise ValueError('Deployment ledger exceeds its bound.')
    data=json.loads(path.read_text(encoding='utf-8'))
    if data.get('version')!=1:raise ValueError('Unknown deployment ledger version.')
    return data


def save(root,data):
    data['updated_at']=int(time.time())
    descriptor,name=tempfile.mkstemp(prefix='.deploy-state-',dir=root)
    try:
        with os.fdopen(descriptor,'w',encoding='utf-8') as output:
            json.dump(data,output,separators=(',',':'));output.write('\n');output.flush();os.fsync(output.fileno())
        os.chmod(name,0o600);os.replace(name,root/'.deploy-state.json')
        if os.name!='nt':
            fd=os.open(root,os.O_RDONLY)
            try:os.fsync(fd)
            finally:os.close(fd)
    finally:
        if os.path.exists(name):os.unlink(name)


def bundle(root,value,tag):
    path=Path(value)
    resolved=path.resolve(strict=True)
    # Local/manual deployment may use the root; CI bundles must match the exact SHA.
    if resolved!=root and resolved!=root/'.releases'/tag:raise ValueError('Release bundle is outside the authorized root/SHA.')
    if path.is_symlink():raise ValueError('Release bundle must not be a symlink.')
    if os.name!='nt':
        for item in (root,resolved,resolved/'deploy',resolved/'deploy/deploy.sh',resolved/'deploy/state.py'):
            if item.is_symlink() or item!=root and not item.resolve().is_relative_to(resolved):raise ValueError('Release bundle contains a symlink escape.')
            info=item.stat()
            if info.st_uid not in (0,root.stat().st_uid) or info.st_mode & (stat.S_IWGRP|stat.S_IWOTH):
                raise ValueError('Untrusted release bundle ownership or permissions.')
    return str(resolved)


def finish(data,outcome):
    if outcome not in TERMINAL:raise ValueError('Unknown terminal outcome.')
    if data.get('outcome') not in ('running',None):return
    if outcome!='succeeded' and data.get('selected'):
        data['failed']=list(dict.fromkeys([*data.get('failed',[]),data['selected']]))
    data['outcome']=outcome
    data['history']=[*data.get('history',[]),{key:data.get(key) for key in ('selected','previous','stage','outcome','updated_at')}][-40:]


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',required=True,type=Path)
    commands=parser.add_subparsers(dest='command',required=True)
    begin=commands.add_parser('begin');begin.add_argument('--sha',required=True);begin.add_argument('--previous',default='');begin.add_argument('--bundle',required=True);begin.add_argument('--retry',action='store_true')
    stage=commands.add_parser('stage');stage.add_argument('stage',choices=('selected','pulled','backing-up','backed-up','replacing','public-health'))
    end=commands.add_parser('finish');end.add_argument('outcome',choices=sorted(TERMINAL))
    commands.add_parser('status');commands.add_parser('recovery-info');commands.add_parser('prune')
    args=parser.parse_args(argv);root=args.root.resolve(strict=True)
    try:
        data=load(root)
        if args.command=='begin':
            if not TAG.fullmatch(args.sha) or args.previous and not TAG.fullmatch(args.previous):raise ValueError('Invalid release SHA.')
            if data.get('outcome')=='running':raise ValueError('Interrupted release requires deploy/recover.sh before another deployment.')
            if args.sha in data.get('failed',[]) and not args.retry:raise ValueError('Release is quarantined. Review the failure before explicit CITYREPORT_DEPLOY_RETRY=1.')
            if len(data.get('failed',[]))>=100 and args.sha not in data['failed']:raise ValueError('Quarantine ledger is full; operator review is required.')
            location=bundle(root,args.bundle,args.sha)
            if args.retry:data['failed']=[sha for sha in data.get('failed',[]) if sha!=args.sha]
            data.update(selected=args.sha,previous=args.previous,bundle=location,stage='selected',outcome='running')
        elif args.command=='stage':
            if data.get('outcome')!='running':raise ValueError('No deployment is in progress.')
            data['stage']=args.stage
        elif args.command=='finish':finish(data,args.outcome)
        elif args.command=='status':print(json.dumps(data));return 0
        elif args.command=='recovery-info':
            if data.get('outcome')!='running':return 3
            for key in ('selected','previous'):
                if not TAG.fullmatch(data.get(key,'')):raise ValueError('Recovery requires exact selected and previous SHAs.')
            location=bundle(root,data['bundle'],data['selected'])
            print(data['selected']);print(data['previous']);print(location);return 0
        elif args.command=='prune':
            # Only complete, generated backup sets are eligible. Never touch volume data.
            backups=root/'backups'
            if backups.is_symlink():raise ValueError('Backup directory must not be a symlink.')
            sets=sorted((p for p in backups.glob('postgres-*.dump') if re.fullmatch(r'postgres-\d{8}T\d{6}Z-\d+\.dump',p.name) and not p.is_symlink() and p.with_suffix('.verified').is_file()),key=lambda p:p.name,reverse=True)
            for path in sets[7:]:
                for suffix in ('.dump','.attachments.json','.attachments.tar','.verified'):
                    member=path.with_suffix(suffix)
                    if member.parent.resolve()!=backups.resolve() or member.is_symlink():raise ValueError('Unsafe backup retention path.')
                    member.unlink(missing_ok=True)
            releases=root/'.releases'
            if releases.is_symlink():raise ValueError('Release directory must not be a symlink.')
            candidates=sorted((p for p in releases.glob('sha-*') if TAG.fullmatch(p.name) and p.is_dir() and not p.is_symlink()),key=lambda p:p.stat().st_mtime,reverse=True)
            protected={data.get('selected'),data.get('previous')}
            for path in candidates[5:]:
                if path.name in protected:continue
                if path.resolve().parent!=releases.resolve():raise ValueError('Unsafe release retention path.')
                shutil.rmtree(path)
            manifests=root/'.release-manifests'
            if manifests.is_symlink():raise ValueError('Manifest directory must not be a symlink.')
            keep={p.name for p in candidates[:5]}|protected
            for path in manifests.glob('sha-*.yaml'):
                if TAG.fullmatch(path.stem) and path.stem not in keep and not path.is_symlink():path.unlink()
            log=root/'.deploy-audit.log'
            if log.is_symlink():raise ValueError('Audit log must not be a symlink.')
            if log.exists() and log.stat().st_size>1048576:
                os.replace(log,root/'.deploy-audit.log.previous')
            return 0
        save(root,data);return 0
    except ValueError as error:
        print(str(error));return 2
    except (OSError,KeyError,TypeError):
        print('Deployment state operation failed. Preserve state and inspect the private ledger/configuration.');return 2


if __name__=='__main__':raise SystemExit(main())
