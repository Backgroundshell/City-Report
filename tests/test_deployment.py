"""Private Gemini configuration file checks. All files are temporary fixtures."""
from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import getpass
import json
import os
import shutil
import subprocess
import textwrap

spec = importlib.util.spec_from_file_location(
    "configure_gemini", Path(__file__).resolve().parents[1] / "deploy/configure_gemini.py"
)
configure_gemini = importlib.util.module_from_spec(spec)
spec.loader.exec_module(configure_gemini)


class GeminiConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / ".env.production"
        self.original = ("# Keep server settings\nPOSTGRES_PASSWORD=fixture-database\n"
                         "GEMINI_API_KEY=old-fixture\nGEMINI_MODEL=existing-model\n"
                         "export GEMINI_API_KEY=duplicate-fixture\nIMAGE_TAG=sha-fixture\n")
        self.path.write_text(self.original)

    def test_key_update_preserves_database_and_release_settings(self):
        configure_gemini.update_environment(self.path, "new$private'fixture")
        result = self.path.read_text()
        self.assertIn("POSTGRES_PASSWORD=fixture-database", result)
        self.assertIn("IMAGE_TAG=sha-fixture", result)
        self.assertIn("GEMINI_MODEL=existing-model", result)
        self.assertEqual(result.count("GEMINI_API_KEY="), 1)
        self.assertNotIn("old-fixture", result)
        self.assertNotIn("duplicate-fixture", result)
        self.assertEqual(list(self.path.parent.glob(".env.gemini-*")), [])
        if configure_gemini.os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    def test_invalid_key_leaves_original_file_unchanged(self):
        for key in ("", "value\nGEMINI_MODEL=bad", "white space", "tab\tkey", "\x00key"):
            with self.subTest(key=repr(key)):
                with self.assertRaises(ValueError):
                    configure_gemini.update_environment(self.path, key)
                self.assertEqual(self.path.read_text(), self.original)

    def test_missing_environment_file_is_not_created(self):
        missing = self.path.parent / "missing.env"
        with self.assertRaises(ValueError):
            configure_gemini.update_environment(missing, "private-fixture")
        self.assertFalse(missing.exists())

    def test_terminal_prompt_never_prints_the_key(self):
        output = io.StringIO()
        with patch.object(configure_gemini.getpass, "getpass", return_value="secret-fixture-value"), redirect_stdout(output):
            self.assertEqual(configure_gemini.main(["--env-file", str(self.path), "--model", "test-model"]), 0)
        self.assertNotIn("secret-fixture-value", output.getvalue())
        self.assertIn("GEMINI_MODEL=test-model", self.path.read_text())
        self.assertIn("No containers were changed", output.getvalue())

    def test_non_private_prompt_fails_without_writing(self):
        output = io.StringIO()
        with patch.object(configure_gemini.getpass, "getpass", side_effect=getpass.GetPassWarning), redirect_stdout(output):
            self.assertEqual(configure_gemini.main(["--env-file", str(self.path)]), 1)
        self.assertEqual(self.path.read_text(), self.original)

    def test_invalid_model_leaves_original_file_unchanged(self):
        with self.assertRaises(ValueError):
            configure_gemini.update_environment(self.path, "private-fixture", "model\nNEW=value")
        self.assertEqual(self.path.read_text(), self.original)


@unittest.skipUnless(os.name != 'nt' and shutil.which('bash'), 'Runs in the Linux container and CI')
class DeploymentScriptTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root/'deploy').mkdir()
        self.script = self.root/'deploy/deploy.sh'
        self.script.write_bytes((Path(__file__).resolve().parents[1]/'deploy/deploy.sh').read_bytes())
        (self.root/'.env.production').write_text('Synthetic environment fixture\n')
        (self.root/'.deployed-image-tag').write_text('sha-'+'a'*40+'\n')
        self.log = self.root/'calls.jsonl'
        mock = self.root/'docker'
        mock.write_text(textwrap.dedent('''\
            #!/usr/bin/env python3
            import json, os, sys
            args = sys.argv[1:]
            with open(os.environ['MOCK_LOG'], 'a') as log:
                log.write(json.dumps(args)+'\\n')
            mode = os.environ.get('MOCK_MODE','success')
            if args[0] == 'inspect':
                print('false' if mode == 'stopped' else 'true')
            if 'ps' in args and '--quiet' in args and mode != 'missing':
                print('synthetic-database')
            if 'pg_dump' in args:
                if mode == 'backup-failed': sys.exit(1)
                if mode != 'empty-backup': print('synthetic-dump')
            if 'pg_restore' in args and mode == 'invalid-backup': sys.exit(1)
            if 'up' in args and mode == 'unhealthy': sys.exit(1)
        '''))
        mock.chmod(0o755)

    def run_script(self, mode):
        env = {**os.environ,'PATH':str(self.root)+os.pathsep+os.environ['PATH'],
               'MOCK_LOG':str(self.log),'MOCK_MODE':mode}
        result = subprocess.run(['bash',str(self.script),'sha-'+'b'*40],env=env,capture_output=True,text=True)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        return result, calls

    def assert_stopped_before_up(self, mode):
        result, calls = self.run_script(mode)
        self.assertNotEqual(result.returncode,0)
        self.assertFalse(any('up' in call for call in calls))
        self.assertEqual((self.root/'.deployed-image-tag').read_text(),'sha-'+'a'*40+'\n')

    def test_stopped_database_blocks_replacement(self):
        self.assert_stopped_before_up('stopped')

    def test_missing_existing_database_blocks_replacement(self):
        self.assert_stopped_before_up('missing')

    def test_backup_failure_blocks_replacement(self):
        self.assert_stopped_before_up('backup-failed')

    def test_empty_backup_blocks_replacement(self):
        self.assert_stopped_before_up('empty-backup')

    def test_unreadable_backup_blocks_replacement(self):
        self.assert_stopped_before_up('invalid-backup')

    def test_valid_backup_precedes_up_and_records_healthy_tag(self):
        result, calls = self.run_script('success')
        self.assertEqual(result.returncode,0,result.stderr)
        operations = ['pg_dump' if 'pg_dump' in call else 'pg_restore' if 'pg_restore' in call
                      else 'up' for call in calls if any(value in call for value in ('pg_dump','pg_restore','up'))]
        self.assertEqual(operations,['pg_dump','pg_restore','up'])
        backup = next((self.root/'backups').glob('*.dump'))
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode),0o600)
        self.assertEqual((self.root/'.deployed-image-tag').read_text(),'sha-'+'b'*40+'\n')

    def test_failed_health_check_preserves_previous_release_marker(self):
        result, _ = self.run_script('unhealthy')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual((self.root/'.deployed-image-tag').read_text(),'sha-'+'a'*40+'\n')


@unittest.skipUnless(os.name != 'nt' and shutil.which('bash'), 'Runs in the Linux container and CI')
class ImagePublicationTests(unittest.TestCase):
    def run_publication(self, mode):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        workflow = (Path(__file__).resolve().parents[1]/'.github/workflows/cd.yml').read_text()
        script = root/'publish.sh'
        script.write_text(textwrap.dedent(workflow.split('run: |\n',1)[1]))
        mock = root/'docker'
        mock.write_text(textwrap.dedent('''\
            #!/usr/bin/env python3
            import json, os, sys
            args = sys.argv[1:]
            with open(os.environ['MOCK_LOG'],'a') as log:
                log.write(json.dumps(args)+'\\n')
            mode = os.environ['MOCK_MODE']
            if args[:2] == ['manifest','inspect']:
                if mode in ('new','stale'):
                    print('manifest unknown',file=sys.stderr)
                    sys.exit(1)
                if mode == 'denied':
                    print('unauthorized',file=sys.stderr)
                    sys.exit(1)
            if args[:2] == ['image','inspect']:
                remote = args[-1].startswith('ghcr.io/')
                print('sha256:conflicting' if mode == 'conflict' and remote else 'sha256:expected')
        '''))
        mock.chmod(0o755)
        curl = root/'curl'
        curl.write_text("#!/usr/bin/env python3\nimport json,os\nprint(json.dumps({'object':{'sha':('a' if os.environ['MOCK_MODE']=='stale' else 'b')*40}}))\n")
        curl.chmod(0o755)
        log = root/'calls.jsonl'
        env = {**os.environ,'PATH':str(root)+os.pathsep+os.environ['PATH'],
               'MOCK_LOG':str(log),'MOCK_MODE':mode,'RELEASE_SHA':'b'*40,
               'REPOSITORY':'Backgroundshell/City-Report','GH_TOKEN':'synthetic-token',
               'GITHUB_STEP_SUMMARY':str(root/'summary.md')}
        result = subprocess.run(['bash',str(script)],env=env,cwd=root,capture_output=True,text=True)
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        return result,[call[-1] for call in calls if call[:2] == ['image','push']]

    def test_new_release_publishes_all_three_sha_tags_before_main(self):
        result,pushes = self.run_publication('new')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(len(pushes),6)
        self.assertTrue(all(':sha-' in tag for tag in pushes[:3]))
        self.assertTrue(all(tag.endswith(':main') for tag in pushes[3:]))
        for service in ('frontend','backend','database'):
            self.assertTrue(any('-'+service+':sha-' in tag for tag in pushes))

    def test_identical_existing_sha_tags_are_never_pushed_again(self):
        result,pushes = self.run_publication('identical')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(len(pushes),3)
        self.assertTrue(all(tag.endswith(':main') for tag in pushes))

    def test_conflicting_sha_tags_stop_before_any_push(self):
        result,pushes = self.run_publication('conflict')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(pushes,[])

    def test_registry_permission_failure_cannot_be_treated_as_missing_tag(self):
        result,pushes = self.run_publication('denied')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(pushes,[])

    def test_older_successful_run_cannot_move_main_tags_backwards(self):
        result,pushes = self.run_publication('stale')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(len(pushes),3)
        self.assertTrue(all(':sha-' in tag for tag in pushes))
