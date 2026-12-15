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
from itertools import takewhile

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
        for name in ('state.py','recover.sh'):
            (self.root/'deploy'/name).write_bytes((Path(__file__).resolve().parents[1]/'deploy'/name).read_bytes())
        (self.root/'.env.production').write_text('Synthetic environment fixture\n')
        (self.root/'.deployed-image-tag').write_text('sha-'+'a'*40+'\n')
        (self.root/'compose.production.yaml').write_text('services: {}\n')
        (self.root/'.deployed-compose.yaml').write_text('services: {}\n')
        (self.root/'.release-manifests').mkdir()
        (self.root/'.release-manifests'/('sha-'+'a'*40+'.yaml')).write_text('services: {}\n')
        self.log = self.root/'calls.jsonl'
        mock = self.root/'docker'
        mock.write_text(textwrap.dedent('''\
            #!/usr/bin/env python3
            import json, os, sys
            args = sys.argv[1:]
            with open(os.environ['MOCK_LOG'], 'a') as log:
                log.write(json.dumps(args)+'\\n')
            mode = os.environ.get('MOCK_MODE','success')
            if '--images' in args:
                for service in ('frontend','backend','database'):
                    print('registry/cityreport-'+service+':'+os.environ['IMAGE_TAG'])
            if args[:2]==['image','inspect'] and mode=='missing-image':sys.exit(1)
            if 'db-status' in args and mode=='incompatible-rollback':sys.exit(1)
            if 'up' in args and mode in ('compatible-rollback','incompatible-rollback') and os.environ['IMAGE_TAG'].endswith('b'*40):sys.exit(1)
            if 'public-health' in args and mode=='public-failed':sys.exit(1)
            if args[0] == 'inspect':
                print('false' if mode == 'stopped' else 'true')
            if 'ps' in args and '--quiet' in args and mode != 'missing':
                print('synthetic-'+args[-1])
            if 'pg_dump' in args:
                if mode == 'backup-failed': sys.exit(1)
                if mode != 'empty-backup': print('synthetic-dump')
            if 'pg_restore' in args and mode == 'invalid-backup': sys.exit(1)
            if 'preflight' in args and mode == 'backup-full-disk': sys.exit(1)
            if 'manifest' in args and mode != 'empty-file-manifest': print('{"version":1,"metadata":[],"files":[]}')
            if '-cf' in args and mode != 'empty-file-archive': print('synthetic-file-archive')
            if 'verify-archive' in args and mode == 'invalid-file-archive': sys.exit(1)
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
    def test_missing_image_blocks_replacement(self):
        self.assert_stopped_before_up('missing-image')
    def test_compatible_failure_restores_old_application_without_advancing_marker(self):
        result,calls=self.run_script('compatible-rollback')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Previous compatible application release restored',result.stderr)
        self.assertEqual(sum('up' in call for call in calls),2)
        self.assertEqual((self.root/'.deployed-image-tag').read_text(),'sha-'+'a'*40+'\n')
        self.assertFalse(any('down' in call for call in calls))
    def test_incompatible_reader_stops_without_restoring_data_or_starting_old_images(self):
        result,calls=self.run_script('incompatible-rollback')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Writers remain stopped',result.stderr)
        self.assertEqual(sum('up' in call for call in calls),1)
        self.assertFalse(any('down' in call for call in calls))
    def test_public_failure_cannot_advance_successful_marker(self):
        result,calls=self.run_script('public-failed')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual((self.root/'.deployed-image-tag').read_text(),'sha-'+'a'*40+'\n')

    def test_missing_existing_database_blocks_replacement(self):
        self.assert_stopped_before_up('missing')

    def test_backup_failure_blocks_replacement(self):
        self.assert_stopped_before_up('backup-failed')

    def test_empty_backup_blocks_replacement(self):
        self.assert_stopped_before_up('empty-backup')

    def test_unreadable_backup_blocks_replacement(self):
        self.assert_stopped_before_up('invalid-backup')

    def test_attachment_failures_preserve_release_and_restart_previous_backend(self):
        for mode in ('backup-full-disk','empty-file-manifest','empty-file-archive','invalid-file-archive'):
            with self.subTest(mode=mode):
                self.log.unlink(missing_ok=True)
                (self.root/'.deploy-state.json').unlink(missing_ok=True)
                result,calls=self.run_script(mode)
                self.assertNotEqual(result.returncode,0)
                self.assertFalse(any('up' in call for call in calls))
                self.assertTrue(any(call==['start','synthetic-backend'] for call in calls))
                self.assertEqual((self.root/'.deployed-image-tag').read_text(),'sha-'+'a'*40+'\n')

    def test_valid_backup_precedes_up_and_records_healthy_tag(self):
        result, calls = self.run_script('success')
        self.assertEqual(result.returncode,0,result.stderr)
        operations = ['pg_dump' if 'pg_dump' in call else 'pg_restore' if 'pg_restore' in call
                      else 'up' for call in calls if any(value in call for value in ('pg_dump','pg_restore','up'))]
        self.assertEqual(operations,['pg_dump','pg_restore','up'])
        stopped=next(index for index,call in enumerate(calls) if 'stop' in call)
        dumped=next(index for index,call in enumerate(calls) if 'pg_dump' in call)
        verified=next(index for index,call in enumerate(calls) if 'verify-archive' in call)
        started=next(index for index,call in enumerate(calls) if 'up' in call)
        self.assertLess(stopped,dumped);self.assertLess(dumped,verified);self.assertLess(verified,started)
        backup = next((self.root/'backups').glob('*.dump'))
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode),0o600)
        self.assertEqual((self.root/'.deployed-image-tag').read_text(),'sha-'+'b'*40+'\n')

    def test_failed_health_check_preserves_previous_release_marker(self):
        result, _ = self.run_script('unhealthy')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual((self.root/'.deployed-image-tag').read_text(),'sha-'+'a'*40+'\n')

    def test_automatic_deployment_requires_existing_database_even_without_marker(self):
        (self.root/'.deployed-image-tag').unlink()
        with patch.dict(os.environ, {'CITYREPORT_REQUIRE_EXISTING':'1'}):
            result, calls = self.run_script('missing')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any('up' in call for call in calls))
        self.assertFalse((self.root/'.deployed-image-tag').exists())

    def test_versioned_source_keeps_backups_and_marker_in_existing_project(self):
        bundle = self.root/'.releases'/('sha-'+'b'*40)
        (bundle/'deploy').mkdir(parents=True)
        source = bundle/'deploy/deploy.sh'
        source.write_bytes(self.script.read_bytes())
        (bundle/'deploy/state.py').write_bytes((self.root/'deploy/state.py').read_bytes())
        (bundle/'compose.production.yaml').write_text('services: {}\n')
        self.script = source
        with patch.dict(os.environ, {'CITYREPORT_DEPLOY_ROOT':str(self.root)}):
            result, calls = self.run_script('success')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(list((self.root/'backups').glob('*.dump')))
        self.assertFalse((bundle/'backups').exists())
        self.assertEqual((self.root/'.deployed-image-tag').read_text(), 'sha-'+'b'*40+'\n')
        compose_calls = [call for call in calls if '--file' in call]
        self.assertTrue(compose_calls)
        self.assertTrue(all(call[call.index('--file')+1] == str(bundle/'compose.production.yaml') for call in compose_calls))

    def test_concurrent_deployment_stops_before_docker_operations(self):
        import fcntl
        with (self.root/'.deploy.lock').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = subprocess.run(['bash',str(self.script),'sha-'+'b'*40],capture_output=True,text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Another deployment', result.stderr)
        self.assertFalse(self.log.exists())
        self.assertEqual((self.root/'.deployed-image-tag').read_text(), 'sha-'+'a'*40+'\n')


@unittest.skipUnless(os.name != 'nt' and shutil.which('bash'), 'Runs in the Linux container and CI')
class ImagePublicationTests(unittest.TestCase):
    def run_publication(self, mode):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        workflow = (Path(__file__).resolve().parents[1]/'.github/workflows/cd.yml').read_text()
        script = root/'publish.sh'
        body = workflow.split('        run: |\n', 1)[1].splitlines()
        script.write_text(textwrap.dedent('\n'.join(takewhile(
            lambda line: not line.strip() or line.startswith('          '), body))) + '\n')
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


@unittest.skipUnless(os.name != 'nt' and shutil.which('bash'), 'Runs in the Linux container and CI')
class AutomaticDeploymentTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.temporary = self.root/'temporary'
        self.temporary.mkdir()
        self.log = self.root/'calls.jsonl'
        self.env = {**os.environ, 'PATH':str(self.root)+os.pathsep+os.environ['PATH'],
            'RUNNER_TEMP':str(self.temporary), 'MOCK_LOG':str(self.log),
            'RELEASE_SHA':'b'*40, 'AWS_HOST':'example.test', 'AWS_USER':'ubuntu',
            'AWS_DEPLOY_PATH':'/home/ubuntu/cityreport', 'AWS_SSH_PORT':'22',
            'AWS_SSH_PRIVATE_KEY':'synthetic-private-fixture', 'AWS_SSH_KNOWN_HOSTS':'synthetic-public-fixture'}
        self.script = Path(__file__).resolve().parents[1]/'deploy/deploy-from-ci.sh'
        keygen = self.root/'ssh-keygen'
        keygen.write_text("#!/usr/bin/env python3\nimport os,sys\nsys.exit(1 if os.environ.get('MOCK_BAD_KEY') or ('-F' in sys.argv and os.environ.get('MOCK_BAD_PIN')) else 0)\n")
        keygen.chmod(0o755)
        ssh = self.root/'ssh'
        ssh.write_text(textwrap.dedent('''\
            #!/usr/bin/env python3
            import io, json, os, stat, sys, tarfile
            from pathlib import Path
            args = sys.argv[1:]
            private = Path(args[args.index('-i')+1])
            assert stat.S_IMODE(private.stat().st_mode) == 0o600
            upload = 'tar -xzf' in args[-1]
            if upload:
                with tarfile.open(fileobj=io.BytesIO(sys.stdin.buffer.read()),mode='r:gz') as archive:
                    assert set(archive.getnames()) == {'compose.production.yaml','deploy/deploy.sh','deploy/state.py','deploy/recover.sh'}
            with open(os.environ['MOCK_LOG'],'a') as log:
                log.write(json.dumps(args)+'\\n')
            mode = os.environ.get('MOCK_MODE','success')
            if mode == ('upload-failed' if upload else 'deploy-failed'): sys.exit(1)
        '''))
        ssh.chmod(0o755)

    def run_script(self, **changes):
        result = subprocess.run(['bash',str(self.script)],env={**self.env,**changes},capture_output=True,text=True)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        self.assertEqual(list(self.temporary.iterdir()), [], 'Temporary SSH credentials leaked')
        self.assertNotIn(self.env['AWS_SSH_PRIVATE_KEY'],result.stdout+result.stderr)
        return result, calls

    def test_pinned_ssh_transfers_only_deployment_files_then_updates_existing_stack(self):
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(calls), 2)
        for call in calls:
            self.assertIn('StrictHostKeyChecking=yes',call)
            self.assertIn('BatchMode=yes',call)
            self.assertIn('ubuntu@example.test',call)
        self.assertIn('CITYREPORT_REQUIRE_EXISTING=1',calls[1][-1])
        self.assertIn("CITYREPORT_DEPLOY_ROOT='/home/ubuntu/cityreport'",calls[1][-1])
        self.assertIn('sudo -n',calls[1][-1])
        self.assertIn('/.releases/sha-'+'b'*40,calls[1][-1])

    def test_missing_secret_fails_without_connecting(self):
        result, calls = self.run_script(AWS_SSH_PRIVATE_KEY='')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Missing deployment setting: AWS_SSH_PRIVATE_KEY',result.stderr)
        self.assertEqual(calls, [])

    def test_invalid_remote_parameters_fail_before_ssh(self):
        for change in ({'AWS_HOST':'-bad'}, {'AWS_HOST':'host;echo bad'}, {'AWS_USER':'root;id'},
                       {'AWS_DEPLOY_PATH':'/'}, {'AWS_DEPLOY_PATH':'/home/../root'},
                       {'AWS_DEPLOY_PATH':"/home/user'"}, {'AWS_SSH_PORT':'65536'}, {'RELEASE_SHA':'main'}):
            with self.subTest(change=change):
                result, calls = self.run_script(**change)
                self.assertNotEqual(result.returncode,0)
                self.assertEqual(calls, [])

    def test_invalid_key_or_host_pin_aborts_and_cleans_credentials(self):
        for mode in ('MOCK_BAD_KEY','MOCK_BAD_PIN'):
            with self.subTest(mode=mode):
                result, calls = self.run_script(**{mode:'1'})
                self.assertNotEqual(result.returncode,0)
                self.assertEqual(calls, [])

    def test_failed_upload_does_not_attempt_activation(self):
        result, calls = self.run_script(MOCK_MODE='upload-failed')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(len(calls), 1)

    def test_failed_remote_deployment_is_not_reported_as_success(self):
        result, calls = self.run_script(MOCK_MODE='deploy-failed')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(len(calls), 2)
        self.assertNotIn('Deployed sha-',result.stdout)

    def test_stale_main_check_controls_deployment_output(self):
        workflow = (self.script.parents[1]/'.github/workflows/cd.yml').read_text()
        block = workflow.split('      - name: Check that the release is still current\n',1)[1]
        body = block.split('        run: |\n',1)[1].splitlines()
        script = self.root/'check-main.sh'
        script.write_text(textwrap.dedent('\n'.join(takewhile(
            lambda line: not line.strip() or line.startswith('          '),body)))+'\n')
        curl = self.root/'curl'
        curl.write_text("#!/usr/bin/env python3\nimport json,os\nprint(json.dumps({'object':{'sha':os.environ['MOCK_HEAD']}}))\n")
        curl.chmod(0o755)
        for head, expected in (('a'*40,'deploy=false'), ('b'*40,'deploy=true')):
            output = self.root/('output-'+head)
            env = {**self.env,'MOCK_HEAD':head,'GH_TOKEN':'synthetic-token','REPOSITORY':'local/test','GITHUB_OUTPUT':str(output)}
            result = subprocess.run(['bash',str(script)],env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(output.read_text().strip(),expected)


class PublicReadinessTests(unittest.TestCase):
    def test_trusted_origin_and_bounded_readiness(self):
        import release_ops
        from unittest.mock import Mock
        from io import BytesIO
        for value in ('http://example.invalid','https://user:secret@example.invalid','https://example.invalid/path','https://example.invalid/?x=1','https://example.invalid/#x'):
            with self.assertRaises(ValueError):release_ops.origin(value)
        class Response(BytesIO):
            def __init__(self,body,code=200):super().__init__(body);self.code=code
        def response(request,timeout):
            self.assertEqual(timeout,5)
            if request.full_url.endswith('/login'):return Response(b'<form id="login-form">')
            if request.full_url.endswith('/api/ready'):return Response(b'{"status":"ready"}')
            return Response(b'{"user":null}',401)
        client=Mock();client.open.side_effect=response
        self.assertTrue(release_ops.check_public('https://example.invalid',opener=client,pause=lambda _:None))
        client.open.side_effect=lambda *a,**k:Response(b'ok')
        self.assertFalse(release_ops.check_public('https://example.invalid',opener=client,attempts=2,pause=lambda _:None))
        self.assertEqual(client.open.call_count,5)


class DeploymentLedgerTests(unittest.TestCase):
    def setUp(self):
        spec=importlib.util.spec_from_file_location('release_state',Path(__file__).resolve().parents[1]/'deploy/state.py')
        self.state=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.state)
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.root=Path(folder.name)
        (self.root/'deploy').mkdir()
        for name in ('deploy.sh','state.py'):(self.root/'deploy'/name).write_text('# synthetic')
    def command(self,*args):
        return self.state.main(['--root',str(self.root),*args])
    def begin(self,sha='b',retry=False):
        return self.command('begin','--sha','sha-'+sha*40,'--previous','sha-'+'a'*40,'--bundle',str(self.root),*(['--retry'] if retry else []))
    def test_quarantine_explicit_retry_and_new_release(self):
        self.assertEqual(self.begin(),0);self.assertEqual(self.command('finish','failed'),0)
        self.assertEqual(self.begin(),2)
        self.assertEqual(self.begin(retry=True),0);self.assertEqual(self.command('finish','succeeded'),0)
        self.assertEqual(self.begin('c'),0)
    def test_interruption_preserves_stage_and_blocks_overlapping_deployments(self):
        for stage in ('selected','pulled','backing-up','backed-up','replacing','public-health'):
            (self.root/'.deploy-state.json').unlink(missing_ok=True)
            self.assertEqual(self.begin(),0);self.assertEqual(self.command('stage',stage),0)
            self.assertEqual(self.state.load(self.root)['stage'],stage)
            self.assertEqual(self.begin('c'),2)
            self.assertEqual(self.command('finish','interrupted-recovered'),0)
            self.assertIn('sha-'+'b'*40,self.state.load(self.root)['failed'])
    def test_atomic_write_failure_preserves_previous_state(self):
        self.assertEqual(self.begin(),0);before=(self.root/'.deploy-state.json').read_bytes()
        with patch.object(self.state.os,'replace',side_effect=OSError('synthetic disk failure')):
            self.assertEqual(self.command('stage','replacing'),2)
        self.assertEqual((self.root/'.deploy-state.json').read_bytes(),before)
        self.assertEqual(list(self.root.glob('.deploy-state-*')),[])
