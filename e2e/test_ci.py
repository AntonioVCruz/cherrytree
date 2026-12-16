"""Offline negative fixtures for the documented workflow, runner and installer."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

HERE = Path(__file__).resolve().parent


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ci = load('ci', 'ci-run.py')
life = load('life', 'windows_lifecycle.py')
ci.PRIMARY = 'fixtureSuite'
ci.APPROVED_SUITE_SHA256 = ci.hashlib.sha256(ci.PRIMARY.encode()).hexdigest()


def xml(run='fixtureRun', suite='fixtureSuite', ids=None, failure=''):
    rows = ''.join(f'<testcase status="success"><properties><properties name="testCaseUuid" value="{v}"/></properties>{failure}</testcase>' for v in (ids or sorted(ci.CASES)))
    return f'<testsuites tests="3"><testsuite tests="3"><properties><properties name="testSuiteId" value="{suite}"/><properties name="taskId" value="{run}"/></properties>{rows}</testsuite></testsuites>'


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='cherrytree-ci-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = dict(GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_REF='refs/heads/master',
                        GITHUB_SHA='a' * 40, GITHUB_RUN_ID='123', GITHUB_RUN_ATTEMPT='2',
                        TESTRIGOR_API_KEY='synthetic-secret', TESTRIGOR_SUITE_ID='fixtureSuite')

    def test_profile_negatives(self):
        generated = ci.profile(self.env)
        self.assertEqual(generated['harness'], self.env['GITHUB_SHA'])
        self.assertEqual(generated['actions_run_id'], '123')
        self.assertEqual(generated['actions_run_attempt'], '2')
        self.assertEqual(generated['visibility'], 'unknown')
        for key, value in [('GITHUB_REF', 'refs/heads/attacker'), ('GITHUB_EVENT_NAME', 'pull_request'),
                           ('TESTRIGOR_API_KEY', ''), ('TESTRIGOR_SUITE_ID', 'wrong'),
                           ('GITHUB_SHA', ''), ('GITHUB_RUN_ID', ''), ('GITHUB_RUN_ATTEMPT', '')]:
            with self.subTest(key=key), self.assertRaises((ValueError, TypeError)):
                ci.profile({**self.env, key: value})
        # A caller cannot repoint both runtime suite values to a development lane.
        with patch.object(ci, 'PRIMARY', 'developmentLane'), self.assertRaises(ValueError):
            ci.profile({**self.env, 'TESTRIGOR_SUITE_ID': 'developmentLane'})

    def test_report_negatives(self):
        report = self.root / 'report.xml'
        receipt = {'suite': 'fixtureSuite', 'run': 'fixtureRun'}
        for document in [xml(run='staleRun'), xml(suite='wrong'), xml(ids=['wrong'] * 3),
                         xml(failure='<failure/>'), xml(failure='<skipped/>'),
                         xml().replace('tests="3"', 'tests="4"'), '<broken']:
            report.write_text(document, encoding='utf-8')
            with self.subTest(document=document[:80]), self.assertRaises((ValueError, ci.ET.ParseError)):
                ci.junit(report, receipt, time.time() - 1)
        report.write_text(xml(), encoding='utf-8')
        self.assertEqual(ci.junit(report, receipt, time.time() - 1)['tests'], 3)
        os.utime(report, (0, 0))
        with self.assertRaises(ValueError):
            ci.junit(report, receipt, time.time())

    def test_runner_exit_and_artifacts(self):
        for exit_code, document, expected in [(0, xml(), 0), (7, xml(failure='<failure/>'), 7),
                                               (0, xml(run='stale'), 1), (23, None, 23)]:
            out = self.root / str(exit_code) / str(expected)
            def fake(command, **kwargs):
                self.assertNotIn('synthetic-secret', command)
                self.assertNotIn('--explicit-mutations', command)
                self.assertEqual(kwargs['env']['TESTRIGOR_API_KEY'], 'synthetic-secret')
                (out / 'receipt.json').write_text(json.dumps(dict(suite='fixtureSuite', run='fixtureRun', http_status=200)))
                if document:
                    (out / 'raw.xml').write_text(document, encoding='utf-8')
                return subprocess.CompletedProcess(command, exit_code)
            log = io.StringIO()
            with patch.dict(os.environ, self.env, clear=True), patch.object(ci.subprocess, 'run', fake), contextlib.redirect_stdout(log):
                self.assertEqual(ci.run(out), expected)
            self.assertEqual(json.loads((out / 'exit.json').read_text())['cli_exit'], exit_code)
            self.assertNotIn('synthetic-secret', log.getvalue())
            self.assertIn('GitHub Actions run:', log.getvalue())
            self.assertFalse((out / 'raw.xml').exists())
            with patch.dict(os.environ, self.env, clear=True), self.assertRaises(FileExistsError):
                ci.run(out)

    def test_public_link_first_use_and_failure(self):
        receipt = dict(suite='publicFixture', run='failedFixtureRun')
        for visibility, validated, public in [('public', False, False), ('public', True, True), ('private', True, False), ('unknown', False, False)]:
            log = io.StringIO()
            with contextlib.redirect_stdout(log):
                ci.log_link(receipt, visibility, validated)
            self.assertEqual('/public/publicFixture/runs/failedFixtureRun' in log.getvalue(), public)

    def test_preload(self):
        subprocess.run(['node', str(HERE / 'test_ci_client.cjs')], check=True)

    def test_documented_gate(self):
        workflow = (HERE.parent / '.github/workflows/e2e-tests.yml').read_text(encoding='utf-8')
        script = workflow.split('        run: |\n', 1)[1].split('\n\n', 1)[0]
        script = '\n'.join(line[10:] for line in script.splitlines())
        bash = 'C:/Program Files/Git/bin/bash.exe' if os.name == 'nt' else shutil.which('bash')
        for token, suite, expected in [('', '', 'false'), ('x', '', 'false'), ('', 'x', 'false'), ('x', 'x', 'true')]:
            output = self.root / ('gate-' + str(len(list(self.root.iterdir()))))
            result = subprocess.run([bash, '-c', script], env={**os.environ, 'CI_TOKEN': token, 'CI_SUITE': suite,
                                    'GITHUB_OUTPUT': output.as_posix()}, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(output.read_text().strip(), 'ready=' + expected)

    def test_only_two_workflow_settings(self):
        import re
        workflow = (HERE.parent / '.github/workflows/e2e-tests.yml').read_text(encoding='utf-8')
        self.assertEqual(set(re.findall(r'secrets\.([A-Z_]+)', workflow)), {'TESTRIGOR_CI_TOKEN'})
        self.assertEqual(set(re.findall(r'vars\.([A-Z_]+)', workflow)), {'TESTRIGOR_SUITE_ID'})
        self.assertNotIn('environment:', workflow)


@unittest.skipUnless(os.name == 'nt', 'Windows installer fixtures require Windows Python')
class InstallerTests(unittest.TestCase):
    def test_documented_packager_and_installer_commands(self):
        with tempfile.TemporaryDirectory(prefix='cherrytree-package-test-') as temp:
            root = Path(temp)
            source, build, ucrt = (root / name for name in ('source', 'build', 'ucrt64'))
            for folder in (source, build, ucrt / 'bin'):
                folder.mkdir(parents=True)
            for relative in ('license.txt', 'data/script3.js', 'data/styles4.css', 'data/user-style.xml', 'icons/ct_home.svg'):
                path = source / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('synthetic packaging fixture', encoding='utf-8')
            binary = bytearray(80)
            binary[:2] = b'MZ'
            struct.pack_into('<I', binary, 0x3c, 64)
            binary[64:70] = b'PE\x00\x00\x64\x86'
            (build / 'cherrytree.exe').write_bytes(binary)
            (build / 'CMakeCache.txt').write_text('CMAKE_HOME_DIRECTORY:INTERNAL=' + str(source), encoding='utf-8')
            (ucrt / 'bin/gdk-pixbuf-query-loaders.exe').write_bytes(b'synthetic nonexecutable')
            packages = root / 'packages.txt'
            packages.write_text('synthetic inventory', encoding='utf-8')
            archive = root / 'package.zip'
            command = [sys.executable, str(HERE / 'package-windows.py'), '--source', str(source),
                       '--build', str(build), '--ucrt64', str(ucrt), '--revision', '0' * 40,
                       '--packages', str(packages), '--output', str(archive)]
            subprocess.run(command, check=True, capture_output=True)
            bash = 'C:/Program Files/Git/bin/bash.exe'
            install = [bash, str(HERE / 'install-cherrytree.sh'), '--root', (root / 'lanes').as_posix(), '--lane', 'ci']
            env = {**os.environ, 'CHERRYTREE_PYTHON': sys.executable.replace('\\', '/')}
            args = ['install', '--archive', archive.as_posix(), '--sha256', life.digest(archive), '--revision', '0' * 40]
            subprocess.run(install + args, env=env, check=True, capture_output=True)
            subprocess.run(install + args, env=env, check=True, capture_output=True)
            subprocess.run(install + ['status'], env=env, check=True, capture_output=True)
            wrong = args.copy()
            wrong[-1] = '1' * 40
            self.assertNotEqual(subprocess.run(install + wrong, env=env, capture_output=True).returncode, 0)
            bad = root / 'unsafe.zip'
            with zipfile.ZipFile(bad, 'w') as bundle:
                bundle.writestr('../escape', 'unsafe')
            unsafe = [bash, str(HERE / 'install-cherrytree.sh'), '--root', (root / 'unsafe-lanes').as_posix(),
                      '--lane', 'ci', 'install', '--archive', bad.as_posix(), '--sha256', life.digest(bad), '--revision', '0' * 40]
            self.assertNotEqual(subprocess.run(unsafe, env=env, capture_output=True).returncode, 0)
            self.assertFalse((root / 'unsafe-lanes/ci').exists())
            self.assertFalse((root / 'escape').exists())

    def test_interrupted_install_and_unsafe_reuse(self):
        with tempfile.TemporaryDirectory(prefix='cherrytree-install-test-') as temp:
            root = Path(temp)
            archive = root / 'fixture.zip'
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr('../escape', 'unsafe')
            with zipfile.ZipFile(archive) as bundle, self.assertRaises(ValueError):
                life.validate_members(bundle)
            lane = life.Installation(root, 'ci')
            with patch.object(life, 'expand_installation', side_effect=OSError('interrupted extraction')):
                with self.assertRaises(OSError):
                    lane.install(archive, '0' * 64, '0' * 40)
            self.assertFalse(lane.path.exists())
            self.assertEqual(list(root.glob('.install-*')), [])
            lane.path.mkdir()
            (lane.path / 'unowned-document').write_text('preserve')
            with self.assertRaises(ValueError):
                lane.install(archive, '0' * 64, '0' * 40)
            self.assertEqual((lane.path / 'unowned-document').read_text(), 'preserve')


if __name__ == '__main__':
    unittest.main(verbosity=2)
