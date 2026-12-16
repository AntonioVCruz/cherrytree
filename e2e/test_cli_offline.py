"""Exercise the installed 3.0.0 CLI through the actual runner without network.

Supply its bin/run path with --cli-entry. All fetch calls are replaced in the
disposable test root before the production guard is loaded.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from test_ci import ci, RunnerTests, xml


def main(entry):
    package = json.loads((entry.parent.parent / 'package.json').read_text(encoding='utf-8'))
    assert package['version'] == '3.0.0'
    for failed in (False, True):
        setup = RunnerTests()
        setup.setUp()
        try:
            root = setup.root
            (root / 'e2e').mkdir()
            bin_path = root / 'e2e/.cli/node_modules/@testrigor/testrigor-cli/bin/run'
            bin_path.parent.mkdir(parents=True)
            bin_path.write_text('require(' + json.dumps(str(entry)) + ')', encoding='utf-8')
            fixture = '''
const fs = require('node:fs');
globalThis.fetch = async (input, init = {}) => {
  const url = new URL(String(input));
  const json = (obj, status = 200) => new Response(JSON.stringify(obj), {status, headers: {'content-type': 'application/json'}});
  if ((init.method || 'GET') === 'POST') {
    if (JSON.parse(init.body).forceCancelPreviousTesting !== false) throw new Error('Cancellation not disabled');
    fs.writeFileSync(process.env.CHERRYTREE_CI_EVIDENCE + '/fixture-wire.json', init.body, {flag:'wx'});
    return json({result: 'ok', taskId: 'fixtureRun'});
  }
  if (url.pathname.endsWith('/status')) return json({type: 'DESKTOP_RDP', status: 200, detailsUrl: 'https://app.testrigor.com/test-suites/fixtureSuite/runs/fixtureRun'}, STATUS);
  if (url.pathname.endsWith('/junit_report')) return new Response(XML, {status: 200, headers: {'content-type':'application/xml'}});
  throw new Error('Unexpected offline request');
};
'''.replace('STATUS', '230' if failed else '200').replace('XML', json.dumps(xml(failure='<failure message="synthetic-secret"/>' if failed else '')))
            original = (ci.ROOT / 'e2e/ci-client.cjs').read_text(encoding='utf-8')
            (root / 'e2e/ci-client.cjs').write_text('{\n' + fixture + '\n}\n' + original, encoding='utf-8')
            log = io.StringIO()
            output = root / 'evidence'
            # Fingerprint stays tied to the real candidate; only CLI entry and preload are isolated.
            hashes = ci.fingerprint()
            with patch.dict(os.environ, setup.env), patch.object(ci, 'ROOT', root), patch.object(ci, 'fingerprint', return_value=hashes), contextlib.redirect_stdout(log):
                code = ci.run(output)
            assert code != 0 if failed else code == 0, (code, log.getvalue())
            assert json.loads((output / 'exit.json').read_text())['cli_exit'] == code
            assert json.loads((output / 'receipt.json').read_text())['run'] == 'fixtureRun'
            assert (output / 'junit.xml').is_file()
            assert 'synthetic-secret' not in (output / 'junit.xml').read_text()
            assert not (output / 'raw.xml').exists()
            assert json.loads((output / 'fixture-wire.json').read_text())['baselineMutations'] == []
            print('Actual installed CLI + runner, offline ' + ('failure' if failed else 'success') + ': exit ' + str(code) + ', exact receipt, JUnit identity/redaction and cleanup passed.')
        finally:
            setup.doCleanups()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli-entry', type=Path, required=True)
    main(parser.parse_args().cli_entry.resolve())
