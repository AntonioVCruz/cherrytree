# Opt-in Windows desktop CI draft

This is a reviewable Phase 5 draft. Hosted execution is unverified. It does
not enable a schedule, push check or PR check. A successful package job or
skipped desktop job is not desktop E2E proof.

## Two distinct profiles

`package` builds the checked-out source using the repository's UCRT64, GTK3,
CMake and Ninja arrangement, with tests enabled. It packages that source,
executes the documented installer and export probe, then runs CTest. The ZIP,
package inventory and native failure log expire after three days. Four build
workers and a 60-minute limit bound resource use. Pacman packages and the
Windows runner image can change; the resolved inventory identifies this
build. This is not a reproducible-byte build or the existing desktop package.
The job has no testRigor credential. There are no containers to log or stop.
The runner and its local installation are disposable.

`existing-profile` exercises the already installed, operator-managed Windows
desktop ZIP. It does not build or deploy current source. The source revision,
archive digest, fixture assertions and three saved case identities are frozen
in this harness. A changed source or package requires new assertions,
deployment verification and affected execution proof. Never describe this
profile as testing the workflow checkout's application build. Record source
and harness separately in the evidence manifest.

The missing bridge is approval and verification of the candidate ZIP's
installation on the existing cloud desktop. The operator installed the
previous ZIP. CLI `--file-path` support alone does not prove installation for
this DESKTOP_RDP arrangement. No localhost tunnel, public service or GitHub
runner GUI can substitute for that desktop. End-to-end checked-out-source CI
remains pending this deployment dependency.

## Trust, credentials and ownership

Only manual dispatch on `refs/heads/master` reaches jobs. Ref selection is
not an arbitrary checkout input. Protect master and workflow changes before
configuring credentials. There is no `pull_request_target`, `workflow_run`,
untrusted artifact download or PR execution. Every job uses contents-read
permissions and checkout disables persisted credentials. Third-party actions
use full commit SHAs. Node is 22.15.0, Python is 3.13.3 and the CLI is 3.0.0.
The UCRT64 build Python follows the resolved MSYS2 package inventory.

The repository secret `TESTRIGOR_CI_TOKEN` must belong to the designated
primary suite. Use variable `TESTRIGOR_SUITE_ID` for that suite, never a
development lane. The secret is mapped to `TESTRIGOR_API_KEY` only in the
execution step; the gate inspects presence through its environment and emits
one boolean. No token arguments, global default suite or PAT/MCP are used.

These are the only two required GitHub settings. There is no profile JSON,
additional variable or required GitHub environment. The runner derives the
harness commit, Actions run ID, attempt and actor from GitHub automatically.
A tracked SHA-256 binding restricts the target to the selected primary suite
without publishing its ID. Changing the variable to a development lane fails
before any request; designating another CI suite requires a reviewed binding
and case-identity update.

Each manual dispatch must be authorized by the suite owner. The owner
must reserve the primary suite AND its Windows input session across manual,
local, other-suite and other-repository clients. The stable suite concurrency
group has cancellation disabled; GitHub may supersede an older pending job.
It is not a global lock and does not promise every dispatch will execute.

The token holder/suite owner must verify the saved three-case/five-rule
manifest, installed ZIP, idle history, clean owned state and effective suite
settings immediately before dispatching an attempt. Required settings are
sequential cases, zero failed-test reruns and previous clicks Do not retry.
The CI token cannot independently export these settings. The manifest records
them as expected settings, not verified observations. Keep the owner's actual
verification and run permission in the approval ledger. Entering credentials
alone does not verify ownership, cleanup, deployment or retry settings.

Ownership, rotation, account/resource budget and upstream adoption remain
maintainer decisions. Proposed initial owner is the operator of the primary
suite. That owner triages exact receipts in the private service, revokes and
rotates a compromised token, and updates GitHub's secret after rotation.
Removal: disable/delete this workflow, revoke the CI token and remove the
secret and variable after checking for an active remote run.

## Local checks

From the repository root with Python 3.13.3, Node 22.15.0 and Git Bash:

```bash
python e2e/test_ci.py
bash -n e2e/ci-build.sh e2e/install-cherrytree.sh
python e2e/ci-run.py --fingerprint
python e2e/test_cli_offline.py --cli-entry /path/to/testrigor-cli/bin/run
```

The tests use synthetic credentials, XML and filesystem fixtures. They test
the actual workflow gate script, runner exit/evidence paths and CLI preload.
Windows Python also tests interrupted extraction and unowned-directory reuse
against the installer. On Linux that Windows-only test is explicitly skipped.
No fixture starts a cloud run or installs a real desktop application.
The optional CLI fixture uses an already installed exact 3.0.0 CLI and
replaces every fetch before loading the production request guard. It verifies
both real CLI success and failure exits through the actual runner.

## Configuration and dispatch plan (requires separate permission)

Do not set secrets, push, enable Actions or dispatch from these instructions
without operator approval. First review the exact candidate and decide whether
to authorize package preparation, existing-profile execution, or both.

For package preparation, dispatch `e2e-tests.yml` with `mode=package` on the
reviewed master candidate. Inspect native results and the exact ZIP digest.
Known historical Windows native failures remain failures, not advisory passes.
Do not install the resulting ZIP into the cloud desktop without a separate
approved deployment/assertion update and affected verification plan.

For one existing-profile attempt, configure only:

- Repository secret `TESTRIGOR_CI_TOKEN`: the primary suite's CI token.
- Repository variable `TESTRIGOR_SUITE_ID`: the designated primary suite ID.

After the owner verifies and reserves the desktop, dispatch `e2e-tests.yml`
on the reviewed master commit with `mode=existing-profile`. It can run on the
first dispatch; no preliminary skipped run or profile editing is needed.
Every rerun is a new cloud execution and requires the applicable run permission,
fresh idle/cleanup checks and exclusive use for its full duration. GitHub run
identity and the current input hashes are recorded automatically. A missing
secret or variable skips E2E cleanly; that skipped result is not E2E proof.

## Result identity, links and failure handling

The preload constrains authenticated calls to the configured suite and
testRigor hosts. Only an ordinary empty-mutation retest is allowed. It disables
the CLI's automatic previous-run cancellation, rejects duplicate launch
requests, and writes the exact returned task ID immediately. This cancellation
override is offline-tested; server behavior remains a hosted verification
dependency. The owner must still check idle state and reserve exclusive use.
The guard additionally requires a DESKTOP_RDP status read within 60 seconds
with terminal HTTP status 200, 229 or 230 before accepting a launch request.
An active or unknown status fails before the POST.

The runner captures the numeric CLI exit before parsing. Fresh JUnit must
identify the same suite, task and exactly the three intended UUIDs, with no
failures, errors, skips or inconsistent counters. A nonzero CLI exit is
preserved even when evidence validation also fails. A zero exit with missing
or mismatched evidence fails the job. Successful artifacts contain a minimal
reconstructed JUnit plus manifest, receipt, exit and counts. Raw CLI output
is discarded and raw XML is removed after parsing. The upload allowlist
excludes CLI configuration, private suite responses, raw XML and screenshots.
Artifacts expire in three days.

For this private suite the runner prints the GitHub Actions run URL, including
when the CLI fails. It explicitly logs when no identified testRigor run is
available. There is no claim that a current private run has a public URL.
For a future confirmed public suite, first validate one known exact converted
URL in a logged-out browser and confirm the same run. Only after recording
that proof may the link helper replace the leading `/test-suites/` segment
with `/public/`, preserving suite and complete run path. Offline fixtures
exercise both the first-use block and success/failure URL output; they do not
establish logged-out public accessibility. Public mode requires an explicitly
reviewed visibility change; it is not selectable through repository variables.

If the job times out, is canceled, loses its exit or lacks a receipt, keep it
inconclusive and inspect the private suite history before any retry. Do not
cancel an unknown remote run. The cases clean their own GUID-scoped synthetic
files on success. After an interrupted case, the suite owner must recover
only its recorded owned paths and confirm the session is clean before another
dispatch. CI does not delete remote directories or reset the device.
