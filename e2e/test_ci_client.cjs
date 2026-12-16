// Offline tests of the actual CLI preload, including durable acceptance receipts.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'cherrytree-ci-'));
process.env.TESTRIGOR_SUITE_ID = 'fixtureSuite';
process.env.CHERRYTREE_CI_EVIDENCE = root;
let status = 228;
globalThis.fetch = async (input, init) => {
  if ((init.method || 'GET') === 'GET') return new Response(JSON.stringify({type: 'DESKTOP_RDP'}), {status});
  assert.equal(JSON.parse(init.body).forceCancelPreviousTesting, false);
  assert.equal(init.redirect, 'manual');
  return new Response(JSON.stringify({data: {taskId: 'fixtureRun'}}), {status: 200});
};
const {validate} = require('./ci-client.cjs');
const body = {baselineMutations: [], settings: {}, forceCancelPreviousTesting: true};
const url = new URL('https://app.testrigor.com/api/v1/apps/fixtureSuite/retest');
for (const patch of [{explicitMutations: true}, {labels: ['x']}, {branch: {name: 'x'}},
                      {settings: {maximumNumerOfRetries: 1}}, {baselineMutations: [{}]}]) {
  assert.throws(() => validate(url, {method: 'POST', body: JSON.stringify({...body, ...patch})}, 'fixtureSuite'));
}
for (const target of ['https://evil.example/api/v1/apps/fixtureSuite/retest',
                       'https://app.testrigor.com/api/v1/apps/wrong/retest']) {
  assert.throws(() => validate(new URL(target), {method: 'GET'}, 'fixtureSuite'));
}
(async () => {
  try {
    await assert.rejects(fetch(url, {method: 'POST', body: JSON.stringify(body)}));
    await fetch('https://app.testrigor.com/api/v1/apps/fixtureSuite/status');
    await assert.rejects(fetch(url, {method: 'POST', body: JSON.stringify(body)}));
    assert.equal(fs.existsSync(path.join(root, 'request.json')), false);
    status = 200;
    await fetch('https://app.testrigor.com/api/v1/apps/fixtureSuite/status');
    await fetch(url, {method: 'POST', body: JSON.stringify(body)});
    const receipt = JSON.parse(fs.readFileSync(path.join(root, 'receipt.json')));
    assert.equal(receipt.run, 'fixtureRun');
    assert.equal(receipt.suite, 'fixtureSuite');
    await assert.rejects(fetch(url, {method: 'POST', body: JSON.stringify(body)}));
    console.log('CLI preload: seven negative scope/host fixtures, absent/active idle gates, exact receipt and duplicate launch rejection passed.');
  } finally {
    fs.rmSync(root, {recursive: true}); // Only this test's mkdtemp directory.
  }
})().catch(() => { process.exitCode = 1; });
