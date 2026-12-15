"""Image release policy uses synthetic scanner evidence and no Docker daemon."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('image_security', Path(__file__).resolve().parents[1] / 'scripts/scan_images.py')
scan = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scan)
IMAGE = 'sha256:' + 'a' * 64


def report():
    return {'SchemaVersion': 2, 'ArtifactType': 'container_image', 'ArtifactName': IMAGE,
            'Trivy': {'Version': scan.TRIVY_VERSION},
            'Metadata': {'ImageID': IMAGE, 'OS': {'Family': 'alpine', 'Name': '3.25.0'}},
            'Results': [{'Class': 'os-pkgs', 'Type': 'alpine', 'Packages': [{'Name': 'musl'}]},
                        {'Class': 'lang-pkgs', 'Type': 'python-pkg', 'Packages': [{'Name': 'Pillow'}]}]}


class ImageReportTests(unittest.TestCase):
    def test_complete_zero_finding_report_passes(self):
        result = scan.summarize_report(report(), IMAGE, require_python=True)
        self.assertFalse(result['blocked'])
        self.assertEqual(sum(result['counts'].values()), 0)

    def test_unfixed_high_and_critical_findings_block_and_are_retained(self):
        data = report()
        data['Results'][0]['Vulnerabilities'] = [
            {'VulnerabilityID': 'SYNTHETIC-HIGH', 'Severity': 'HIGH', 'PkgName': 'fixture'},
            {'VulnerabilityID': 'SYNTHETIC-CRITICAL', 'Severity': 'CRITICAL', 'FixedVersion': ''}]
        result = scan.summarize_report(data, IMAGE)
        self.assertTrue(result['blocked'])
        self.assertEqual(result['counts']['HIGH'], 1)
        self.assertEqual(result['counts']['CRITICAL'], 1)
        self.assertEqual(len(result['findings']), 2)

    def test_python_findings_block_independently_of_os_findings(self):
        data = report()
        data['Results'][1]['Vulnerabilities'] = [{'VulnerabilityID': 'SYNTHETIC-PYTHON', 'Severity': 'HIGH'}]
        self.assertTrue(scan.summarize_report(data, IMAGE)['blocked'])

    def test_lower_and_unknown_severities_remain_visible(self):
        data = report()
        data['Results'][0]['Vulnerabilities'] = [{'VulnerabilityID': 'SYNTHETIC-' + s, 'Severity': s} for s in ('LOW', 'MEDIUM', 'UNKNOWN')]
        result = scan.summarize_report(data, IMAGE)
        self.assertFalse(result['blocked'])
        self.assertEqual(len(result['findings']), 3)

    def test_wrong_image_or_scanner_identity_is_rejected(self):
        for field in ('image', 'artifact', 'scanner', 'schema', 'kind'):
            with self.subTest(field=field):
                data = report()
                if field == 'image': data['Metadata']['ImageID'] = 'another-image'
                if field == 'artifact': data['ArtifactName'] = 'mutable-tag'
                if field == 'scanner': data['Trivy']['Version'] = 'another-version'
                if field == 'schema': data['SchemaVersion'] = 1
                if field == 'kind': data['ArtifactType'] = 'filesystem'
                with self.assertRaises(ValueError): scan.summarize_report(data, IMAGE)

    def test_missing_inventory_or_unsupported_os_is_rejected(self):
        for field in ('os', 'eol', 'packages', 'python'):
            with self.subTest(field=field):
                data = report()
                if field == 'os': data['Metadata']['OS'] = {}
                if field == 'eol': data['Metadata']['OS']['EOSL'] = True
                if field == 'packages': data['Results'][0]['Packages'] = []
                if field == 'python': data['Results'][1]['Packages'] = []
                with self.assertRaises(ValueError): scan.summarize_report(data, IMAGE, require_python=True)

    def test_unrecognized_finding_is_rejected(self):
        for item in ({'VulnerabilityID': 'fixture', 'Severity': 'NEW'}, {'Severity': 'HIGH'}):
            data = report(); data['Results'][0]['Vulnerabilities'] = [item]
            with self.assertRaises(ValueError): scan.summarize_report(data, IMAGE)

    def test_unknown_or_expired_alpine_branch_cannot_bypass_missing_scanner_eol_catalog(self):
        data = report()
        data['Metadata']['OS']['Name'] = '3.26.0'
        with self.assertRaises(ValueError): scan.summarize_report(data, IMAGE)
        data = report()
        with self.assertRaises(ValueError):
            scan.summarize_report(data, IMAGE, now=datetime(2028, 11, 1, tzinfo=timezone.utc))


class ImageScanCommandTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.cache = self.root / 'cache'
        self.output = self.root / 'output'
        self.now = datetime.now(timezone.utc)
        self.metadata = {'Version': 2, 'UpdatedAt': self.now.isoformat(),
                         'NextUpdate': (self.now + timedelta(hours=12)).isoformat()}
        self.write_database()
        self.commands = []
        self.fixture = report()

    def write_database(self):
        db = self.cache / 'db'; db.mkdir(parents=True, exist_ok=True)
        (db / 'metadata.json').write_text(json.dumps(self.metadata), encoding='utf-8')
        (db / 'trivy.db').write_bytes(b'SYNTHETIC DATABASE VERSION FIXTURE')

    def fake_run(self, command, environment, log):
        self.commands.append(command)
        self.assertFalse(any(key.startswith('TRIVY_') for key in environment))
        if command[1:] == ['--version']: return 'Version: ' + scan.TRIVY_VERSION + '\n'
        if command[:3] == ['docker', 'image', 'inspect']:
            return json.dumps([{'Id': IMAGE, 'RepoDigests': ['fixture@' + IMAGE], 'Architecture': 'amd64'}])
        if '--output' in command:
            Path(command[command.index('--output') + 1]).write_text(json.dumps(self.fixture), encoding='utf-8')
        return ''

    def arguments(self):
        return ['--image', 'backend=fixture:local', '--image', 'frontend=fixture:local',
                '--cache-dir', str(self.cache), '--output-dir', str(self.output)]

    def invoke(self):
        with patch.object(scan, 'run', side_effect=self.fake_run), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return scan.main(self.arguments())

    def test_database_fingerprint_is_recorded(self):
        data = scan.database_evidence(self.cache, self.now)
        self.assertEqual(data['sha256'], hashlib.sha256(b'SYNTHETIC DATABASE VERSION FIXTURE').hexdigest())

    def test_stale_expired_future_and_naive_databases_fail_closed(self):
        changes = [{'UpdatedAt': (self.now - timedelta(hours=49)).isoformat()},
                   {'NextUpdate': (self.now - timedelta(seconds=1)).isoformat()},
                   {'UpdatedAt': (self.now + timedelta(hours=1)).isoformat()},
                   {'UpdatedAt': self.now.replace(tzinfo=None).isoformat()}, {'Version': 1}]
        for changed in changes:
            with self.subTest(changed=changed):
                original = deepcopy(self.metadata)
                self.metadata.update(changed); self.write_database()
                with self.assertRaises((ValueError, TypeError)): scan.database_evidence(self.cache, self.now)
                self.metadata = original

    def test_real_command_options_cannot_filter_findings_or_scan_a_mutable_tag(self):
        with patch.dict(os.environ, {'TRIVY_IGNORE_UNFIXED': 'true', 'TRIVY_SEVERITY': 'LOW'}):
            self.assertEqual(self.invoke(), 0)
        scans = [c for c in self.commands if '--output' in c]
        self.assertEqual(len(scans), 2)
        for command in scans:
            self.assertEqual(command[-1], IMAGE)
            for flag in ('--ignore-unfixed=false', '--ignorefile=', '--config=', '--ignore-policy=', '--skip-db-update'):
                self.assertIn(flag, command)
            self.assertEqual(command[command.index('--severity') + 1], ','.join(scan.SEVERITIES))
        summary = json.loads((self.output / 'summary.json').read_text(encoding='utf-8'))
        self.assertTrue(summary['complete'])
        self.assertEqual(summary['images']['backend']['docker_image_id'], IMAGE)
        self.assertTrue((self.output / 'backend.json').is_file())

    def test_policy_failure_preserves_every_image_report(self):
        self.fixture['Results'][0]['Vulnerabilities'] = [{'VulnerabilityID': 'SYNTHETIC-HIGH', 'Severity': 'HIGH'}]
        self.assertEqual(self.invoke(), 1)
        summary = json.loads((self.output / 'summary.json').read_text(encoding='utf-8'))
        self.assertTrue(summary['complete'])
        self.assertEqual(len(summary['images']), 2)
        self.assertTrue((self.output / 'frontend.json').is_file())

    def test_scanner_error_returns_failure_with_incomplete_summary(self):
        with patch.object(scan, 'run', side_effect=RuntimeError('synthetic scanner failure')), redirect_stderr(io.StringIO()):
            self.assertEqual(scan.main(self.arguments()), 2)
        summary = json.loads((self.output / 'summary.json').read_text(encoding='utf-8'))
        self.assertFalse(summary['complete'])
        self.assertIn('synthetic scanner failure', summary['error'])

    def test_unsafe_duplicate_names_and_existing_evidence_are_rejected(self):
        for images in (['../private=fixture'], ['backend=a', 'backend=b']):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
                scan.main(['--output-dir', str(self.output)] + [arg for image in images for arg in ('--image', image)])
            self.assertEqual(result.exception.code, 2)
        self.output.mkdir(); (self.output / 'prior.json').write_text('{}', encoding='utf-8')
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result: scan.main(self.arguments())
        self.assertEqual(result.exception.code, 2)
