"""Fail-closed runner for the existing, operator-installed Windows package.

Uses only a suite CI token. No MCP, settings writes, file upload or root sync.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

PRIMARY = os.environ.get('TESTRIGOR_SUITE_ID', '')
# Bind this contribution to the selected primary without publishing its ID.
# A different CI suite needs explicit designation and a reviewed identity update.
APPROVED_SUITE_SHA256 = 'a9d3d316ef91b237e2118e73b648b3f44417f2b0900b105269799f04acbe34d2'
SOURCE = '40ed153a6dcf23b0f6947ac8e1f63ff68b12496f'
ARCHIVE = 'e98c618c3d032f77ed28bb4261ab0fd497f249046a5a417e14a80a1fc39ee4e6'
CASES = {'2026f066-cc63-4b8e-97a7-1c0ceafd90c4',
         '8268b385-5c41-484c-ab31-2e954fb4eb46',
         '5445d001-c78c-4d38-8741-3d8fd5b0c83d'}
ROOT = Path(__file__).resolve().parent.parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprint():
    paths = sorted(p for folder in ('test-cases', 'rules', 'fixtures')
                   for p in (ROOT / 'e2e' / folder).rglob('*') if p.is_file())
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def profile(env):
    require(env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
            and env.get('GITHUB_REF') == 'refs/heads/master', 'Untrusted ref/event')
    require(env.get('TESTRIGOR_API_KEY') and re.fullmatch(r'[A-Za-z0-9]+', PRIMARY)
            and env.get('TESTRIGOR_SUITE_ID') == PRIMARY
            and hashlib.sha256(PRIMARY.encode()).hexdigest() == APPROVED_SUITE_SHA256,
            'Missing credentials or wrong suite; no run')
    require(re.fullmatch(r'[0-9a-f]{40}', env.get('GITHUB_SHA', ''))
            and re.fullmatch(r'[1-9][0-9]*', env.get('GITHUB_RUN_ID', ''))
            and re.fullmatch(r'[1-9][0-9]*', env.get('GITHUB_RUN_ATTEMPT', '')),
            'Missing GitHub candidate/dispatch identity')
    return {'suite': PRIMARY, 'source': SOURCE, 'archive_sha256': ARCHIVE,
            'harness': env['GITHUB_SHA'], 'actions_run_id': env['GITHUB_RUN_ID'],
            'actions_run_attempt': env['GITHUB_RUN_ATTEMPT'], 'visibility': 'unknown'}


def junit(path, receipt, started, sanitized_path=None):
    require(path.is_file() and path.stat().st_mtime >= started - 1, 'Missing/stale report')
    data = path.read_bytes()
    require(b'<!DOCTYPE' not in data.upper() and b'<!ENTITY' not in data.upper(), 'Unsafe XML')
    tree = ET.fromstring(data)
    rows = list(tree.iter('testcase'))
    values = lambda node, key: [v.get('value') for v in node.iter() if v.get('name') == key]
    require(values(tree, 'testSuiteId') == [PRIMARY] and values(tree, 'taskId') == [receipt['run']],
            'Wrong suite/run in report')
    ids = [values(row, 'testCaseUuid') for row in rows]
    require(len(rows) == 3 and all(len(v) == 1 for v in ids)
            and {v[0] for v in ids} == CASES, 'Wrong case/multiplicity')
    if sanitized_path:
        safe = ET.Element('testsuite', tests='3')
        failures = 0
        for row, identity in zip(rows, ids):
            entry = ET.SubElement(safe, 'testcase', name=identity[0])
            if row.get('status') != 'success' or any(list(row.iter(tag)) for tag in ('failure', 'error', 'skipped')):
                failures += 1
                ET.SubElement(entry, 'failure', message='Remote case did not pass; inspect authorized testRigor evidence')
        safe.set('failures', str(failures))
        safe.set('errors', '0')
        safe.set('skipped', '0')
        ET.ElementTree(safe).write(sanitized_path, encoding='utf-8', xml_declaration=True)
    require(all(row.get('status') == 'success' for row in rows), 'Nonpassing case')
    require(not any(list(tree.iter(tag)) for tag in ('failure', 'error', 'skipped')), 'Failing/skipped report')
    for suite in tree.iter():
        if suite.tag in ('testsuite', 'testsuites'):
            require(int(suite.get('tests', '-1')) == len(list(suite.iter('testcase'))), 'Inconsistent totals')
            require(all(int(suite.get(k, '0')) == 0 for k in ('failures', 'errors', 'skipped')), 'Nonzero counters')
    return {'tests': 3, 'failures': 0, 'errors': 0, 'skipped': 0, 'sha256': hashlib.sha256(data).hexdigest()}


def log_link(receipt, visibility, public_validated=False):
    actions = f"https://github.com/{os.environ.get('GITHUB_REPOSITORY', 'unknown')}/actions/runs/{os.environ.get('GITHUB_RUN_ID', 'unknown')}"
    if visibility == 'public' and public_validated and receipt:
        require(re.fullmatch(r'[A-Za-z0-9-]+', receipt['run']) is not None, 'Unsafe run ID')
        require(re.fullmatch(r'[A-Za-z0-9]+', receipt['suite']) is not None, 'Unsafe suite ID')
        print(f"testRigor public run: https://app.testrigor.com/public/{receipt['suite']}/runs/{receipt['run']}")
    else:
        print('GitHub Actions run: ' + actions)
        if visibility == 'public':
            print('Public run URL first-use validation pending; no converted URL published.')
    if receipt is None:
        print('No identified testRigor run: not started or identity unavailable; inspect before retrying.')


def run(output):
    # Validate before creating evidence, starting a process or making network calls.
    p = profile(os.environ)
    output.mkdir(parents=True, exist_ok=False)
    started = datetime.now(timezone.utc).timestamp()
    manifest = {'started': started, 'suite': PRIMARY, 'source': SOURCE,
                'harness': os.environ['GITHUB_SHA'], 'inputs': fingerprint(),
                'cli': '3.0.0', 'node': '22.15.0', 'archive_sha256': ARCHIVE,
                'actions_run_id': p['actions_run_id'], 'actions_run_attempt': p['actions_run_attempt'],
                'actor': os.environ.get('GITHUB_ACTOR', 'unknown'),
                'expected_settings': {'failed_test_reruns': 0, 'previous_click_retry': 'Do not retry',
                                      'sequential': True},
                'settings_verification': 'Owner must verify before manual dispatch; not exposed by CI token',
                'visibility': p['visibility'], 'trigger': 'workflow_dispatch'}
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    env = dict(os.environ)
    for key in ('NODE_OPTIONS', 'TR_BRANCH', 'TR_COMMIT'):
        env.pop(key, None)
    env['CHERRYTREE_CI_EVIDENCE'] = str(output.resolve())
    # No saved global defaults, other project credentials or plugins.
    env['TESTRIGOR_CLI_HOME'] = str(output.resolve() / 'cli-home')
    env['NODE_OPTIONS'] = '--require=' + str(ROOT / 'e2e' / 'ci-client.cjs')
    cli = ROOT / 'e2e' / '.cli' / 'node_modules' / '@testrigor' / 'testrigor-cli' / 'bin' / 'run'
    report = output / 'raw.xml'
    receipt = None
    code = None
    try:
        # Discard raw CLI text: it can contain authenticated/private links and remote data.
        result = subprocess.run(['node', str(cli), 'test-suite', 'run', PRIMARY,
                                 '--junit-report-save-path', str(report.resolve())],
                                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        code = result.returncode
        (output / 'exit.json').write_text(json.dumps({'cli_exit': code}) + '\n', encoding='utf-8')
        receipt_path = output / 'receipt.json'
        if receipt_path.is_file():
            receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        require(receipt and receipt['suite'] == PRIMARY and receipt['http_status'] == 200,
                'Missing exact accepted run receipt; inspect before retrying')
        summary = junit(report, receipt, started, output / 'junit.xml')
        (output / 'result.json').write_text(json.dumps(summary) + '\n', encoding='utf-8')
        return code
    except Exception as error:
        print('Evidence incomplete: ' + type(error).__name__ + '; inspect authorized channel before another run.')
        return code if code else 1
    finally:
        try:
            if receipt is None and (output / 'receipt.json').is_file():
                receipt = json.loads((output / 'receipt.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            print('Receipt unreadable; preserve this attempt and inspect authorized history.')
        log_link(receipt, p['visibility'])
        try:
            report.unlink(missing_ok=True)
        except OSError:
            print('Raw report cleanup incomplete; raw report remains excluded from upload.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('ci-evidence'))
    parser.add_argument('--fingerprint', action='store_true')
    args = parser.parse_args()
    if args.fingerprint:
        print(json.dumps(fingerprint(), indent=2))
    else:
        try:
            sys.exit(run(args.output))
        except Exception as error:
            print('CI preflight rejected: ' + type(error).__name__)
            log_link(None, 'unknown')
            sys.exit(1)
