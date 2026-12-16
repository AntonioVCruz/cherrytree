// Adapted from the verified Phase 4 request/receipt guard. No private paths.
const fs = require('node:fs');
const path = require('node:path');
const originalFetch = globalThis.fetch;
let idleCheckedAt = 0;
function check(ok, message) { if (!ok) throw new Error(message); }
function validate(url, init, suite) {
  check(url.protocol === 'https:' && ['app.testrigor.com', 'api2.testrigor.com'].includes(url.hostname), 'Unexpected API host');
  check(url.pathname.startsWith(`/api/v1/apps/${suite}/`), 'Unexpected suite');
  const method = (init.method || 'GET').toUpperCase();
  if (method !== 'GET') {
    check(method === 'POST' && url.pathname === `/api/v1/apps/${suite}/retest`, 'Unexpected write');
    const body = JSON.parse(init.body);
    check(Object.keys(body).every(k => ['forceCancelPreviousTesting', 'settings', 'baselineMutations'].includes(k)), 'Unexpected mutation/filter');
    check(Array.isArray(body.baselineMutations) && body.baselineMutations.length === 0, 'Unexpected case mutation');
    check(JSON.stringify(body.settings || {}) === '{}', 'Unexpected settings');
    // Never cancel another client, even if the pre-dispatch ownership check raced.
    body.forceCancelPreviousTesting = false;
    init.body = JSON.stringify(body);
  }
  return method;
}
globalThis.fetch = async function(input, init = {}) {
  const url = new URL(typeof input === 'string' || input instanceof URL ? input : input.url);
  const suite = process.env.TESTRIGOR_SUITE_ID;
  const headers = new Headers(init.headers ?? (input instanceof Request ? input.headers : undefined));
  const method = validate(url, init, suite);
  headers.set('User-Agent', 'cherrytree-e2e-ci/1.0');
  init = {...init, headers, redirect: 'manual'};
  const dir = process.env.CHERRYTREE_CI_EVIDENCE;
  if (method === 'POST') {
    check(idleCheckedAt > Date.now() - 60000, 'No fresh terminal desktop status; refuse to launch');
    fs.writeFileSync(path.join(dir, 'request.json'), JSON.stringify({suite, at: Date.now()}), {flag: 'wx'});
  }
  const response = await originalFetch(input, init);
  if (method === 'GET' && url.pathname === `/api/v1/apps/${suite}/status`) {
    let data = {};
    try { data = await response.clone().json(); } catch {}
    idleCheckedAt = [200, 229, 230].includes(response.status) && data.type === 'DESKTOP_RDP' ? Date.now() : 0;
  }
  if (method === 'POST') {
    let data = {};
    try { data = await response.clone().json(); } catch {}
    const run = data.taskId ?? data.data?.taskId;
    check(typeof run === 'string' && /^[A-Za-z0-9-]+$/.test(run), 'Run identity unavailable; do not relaunch');
    fs.writeFileSync(path.join(dir, 'receipt.json'), JSON.stringify({suite, run, http_status: response.status, at: Date.now()}), {flag: 'wx'});
  }
  return response;
};
module.exports = {validate};
