"""Prove failure artifacts and cleanup with an intentionally failing synthetic case."""
import importlib.util
import json
import os
from pathlib import Path
import unittest
import zipfile

root=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('browser_checks',root/'tests/browser_checks.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class DiagnosticProbe(module.InterfaceChecks):
    def test_artifact_probe(self):
        self.login(role='resident',width=390)
        self.fail('Intentional diagnostic collection probe')


def main():
    directory=Path(os.environ['CITYREPORT_BROWSER_ARTIFACTS'])/'self-test'
    os.environ['CITYREPORT_BROWSER_ARTIFACTS']=str(directory)
    case=DiagnosticProbe('test_artifact_probe')
    result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([case]))
    assert len(result.failures)==1 and not result.errors
    assert 'Intentional diagnostic collection probe' in result.failures[0][1]
    assert not Path(case.temp.name).exists()
    assert not case.thread.is_alive()
    assert (directory/'test_artifact_probe-0.png').is_file()
    with zipfile.ZipFile(directory/'test_artifact_probe-0.zip') as archive:
        assert any(name.endswith('.trace') for name in archive.namelist())
    errors=json.loads((directory/'test_artifact_probe-errors.json').read_text())
    for key in ('page_errors','server_errors','resource_warnings','diagnostic_errors','unexpected_network'):
        assert not errors[key],errors[key]
    print('PASS intentional failure produced screenshot, trace and console/error JSON; server and temporary database were cleaned up.')


if __name__=='__main__':
    main()
