"""Scan immutable local images and retain unfiltered vulnerability evidence."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

TRIVY_VERSION = '0.77.0'
SEVERITIES = ('UNKNOWN', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL')
DIGEST = re.compile(r'sha256:[0-9a-f]{64}\Z')
# Vendor lifecycle checked on 2026-12-14: https://alpinelinux.org/releases/
# Trivy 0.77.0 predates the Alpine 3.25 EOL catalog entry.
ALPINE_SUPPORT_ENDS = {'3.24': '2028-06-01', '3.25': '2028-11-01'}


def summarize_report(report, image_id, require_python=False, now=None):
    if report.get('SchemaVersion') != 2 or report.get('ArtifactType') != 'container_image':
        raise ValueError('Unsupported image scan report')
    metadata = report.get('Metadata', {})
    if metadata.get('ImageID') != image_id or report.get('ArtifactName') != image_id:
        raise ValueError('Scanner report does not match the inspected immutable image')
    if report.get('Trivy', {}).get('Version') != TRIVY_VERSION:
        raise ValueError('Unexpected scanner version in report')
    if not metadata.get('OS', {}).get('Family') or metadata['OS'].get('EOSL'):
        raise ValueError('Operating system is unknown or no longer supported')
    if metadata['OS']['Family'] == 'alpine':
        branch = '.'.join(str(metadata['OS'].get('Name', '')).split('.')[:2])
        support_ends = ALPINE_SUPPORT_ENDS.get(branch)
        checked_at = now or datetime.now(timezone.utc)
        if not support_ends or checked_at.date().isoformat() >= support_ends:
            raise ValueError('Alpine branch needs a current vendor support assessment')
    results = report.get('Results')
    if not isinstance(results, list) or not any(r.get('Class') == 'os-pkgs' and r.get('Packages') for r in results):
        raise ValueError('OS package inventory is missing')
    if require_python and not any(r.get('Type') == 'python-pkg' and r.get('Packages') for r in results):
        raise ValueError('Backend Python package inventory is missing')
    counts = Counter({severity: 0 for severity in SEVERITIES})
    findings = []
    for result in results:
        for item in result.get('Vulnerabilities') or []:
            severity = item.get('Severity')
            if severity not in SEVERITIES or not item.get('VulnerabilityID'):
                raise ValueError('Vulnerability has no recognized severity or identifier')
            counts[severity] += 1
            findings.append({
                'id': item['VulnerabilityID'], 'severity': severity,
                'package': item.get('PkgName'), 'installed': item.get('InstalledVersion'),
                'fixed': item.get('FixedVersion'), 'class': result.get('Class'),
                'url': item.get('PrimaryURL'),
            })
    return {'os': metadata['OS'], 'counts': dict(counts), 'findings': findings,
            'blocked': bool(counts['HIGH'] or counts['CRITICAL'])}


def database_evidence(cache, now):
    metadata = json.loads((cache / 'db/metadata.json').read_text(encoding='utf-8'))
    updated = datetime.fromisoformat(metadata['UpdatedAt'].replace('Z', '+00:00'))
    expires = datetime.fromisoformat(metadata['NextUpdate'].replace('Z', '+00:00'))
    if metadata.get('Version') != 2 or updated.tzinfo is None or expires.tzinfo is None:
        raise ValueError('Unsupported vulnerability database metadata')
    if updated > now + timedelta(minutes=5) or now - updated > timedelta(hours=48) or expires <= now:
        raise ValueError('Vulnerability database is stale or has an invalid timestamp')
    with (cache / 'db/trivy.db').open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {**metadata, 'sha256': digest}


def run(command, environment, log):
    result = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=660)
    with log.open('a', encoding='utf-8') as stream:
        stream.write(result.stdout + result.stderr)
    if result.returncode:
        raise RuntimeError(f'{Path(command[0]).name} failed; see {log.name}')
    return result.stdout


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', action='append', required=True, metavar='NAME=LOCAL_IMAGE')
    parser.add_argument('--trivy', default='trivy')
    parser.add_argument('--cache-dir', type=Path, default=Path('.artifacts/trivy-cache'))
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--source-revision')
    args = parser.parse_args(argv)
    images = {}
    for value in args.image:
        name, separator, reference = value.partition('=')
        if not separator or not re.fullmatch(r'[a-z][a-z0-9-]{0,31}', name) or not reference or reference.startswith('-') or name in images:
            parser.error('Images must have unique safe names and non-empty local references.')
        images[name] = reference
    if args.source_revision and not re.fullmatch(r'[0-9a-f]{40,64}', args.source_revision):
        parser.error('Source revision must be a full hexadecimal revision identifier.')
    output = args.output_dir.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error('Use a new or empty output directory to preserve previous reports.')
    output.mkdir(parents=True, exist_ok=True)
    cache = args.cache_dir.resolve()
    environment = {key: value for key, value in os.environ.items() if not key.startswith('TRIVY_')}
    summary = {'source_revision': args.source_revision, 'scanner': TRIVY_VERSION,
               'created_at': datetime.now(timezone.utc).isoformat(), 'images': {}, 'complete': False,
               'alpine_support_ends': ALPINE_SUPPORT_ENDS,
               'lifecycle_source': 'https://alpinelinux.org/releases/'}
    code = 2
    try:
        version = run([args.trivy, '--version'], environment, output / 'scanner.log')
        if not re.search(r'^Version: ' + re.escape(TRIVY_VERSION) + r'\s*$', version, re.MULTILINE):
            raise ValueError(f'Trivy {TRIVY_VERSION} is required')
        common = [args.trivy, 'image', '--cache-dir', str(cache), '--config=', '--ignorefile=']
        run(common + ['--download-db-only', '--no-progress'], environment, output / 'scanner.log')
        summary['database'] = database_evidence(cache, datetime.now(timezone.utc))
        blocked = False
        for name, reference in images.items():
            inspected = json.loads(run(['docker', 'image', 'inspect', '--', reference], environment, output / 'inspect.log'))
            if len(inspected) != 1 or not DIGEST.fullmatch(inspected[0].get('Id', '')):
                raise ValueError('Docker did not return one immutable image identity')
            image = inspected[0]
            image_id = image['Id']
            filename = name + '.json'
            run(common + ['--skip-db-update', '--image-src', 'docker', '--scanners', 'vuln',
                          '--pkg-types', 'os,library', '--severity', ','.join(SEVERITIES),
                          '--ignore-unfixed=false', '--ignore-policy=', '--exit-code', '0',
                          '--list-all-pkgs', '--format', 'json', '--no-progress',
                          '--output', str(output / filename), image_id], environment, output / (name + '.log'))
            report_path = output / filename
            assessed = summarize_report(json.loads(report_path.read_text(encoding='utf-8')), image_id, name == 'backend')
            summary['images'][name] = {
                'reference': reference, 'docker_image_id': image_id,
                'manifest_digest': (image.get('Descriptor') or {}).get('digest'),
                'repo_digests': image.get('RepoDigests') or [],
                'architecture': image.get('Architecture'), 'report': filename,
                'report_sha256': hashlib.sha256(report_path.read_bytes()).hexdigest(), **assessed,
            }
            blocked |= assessed['blocked']
            print(name + ': ' + json.dumps(assessed['counts'], sort_keys=True))
        summary['complete'] = True
        code = 1 if blocked else 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        summary['error'] = str(error)
        print('Image assessment failed: ' + str(error), file=sys.stderr)
    finally:
        (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    if code == 1:
        print('Release blocked: HIGH or CRITICAL findings require remediation and a new scan.', file=sys.stderr)
    return code


if __name__ == '__main__':
    sys.exit(main())
