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
