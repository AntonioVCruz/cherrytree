# Windows desktop regression cases

These cases cover three user risks: losing a saved child note, failing to
recover an edit with undo/redo, and accepting an edit in a read-only node.
They complement the native document and utility tests by driving the Windows
tree, editor and native Save As dialog together.

Verification covers one complete unfiltered execution of all three cases and
two consecutive clean executions of the read-only protection case against the
pinned Windows source package. All three cloud cases and flows passed, with
JUnit reporting zero failures, errors or skips. The child CLI exit was not
captured after a local output-mirror error; the operator accepted the cloud,
JUnit and saved-content evidence with that limitation recorded. Syntax checks
and file parsing alone do not establish an execution result.

## Prerequisites

Use a private testRigor Native Desktop suite with an interactive Windows x64
runner and the source-built package described in [README.md](README.md).
The cases currently pin source revision
`40ed153a6dcf23b0f6947ac8e1f63ff68b12496f`, its executable digest and its
synthetic fixture digest. Changing the application or fixture requires
updating those assertions and verifying the affected scope again.

Extract the package under the hosted desktop at no more than two directory
levels, with exactly one `Start-CherryTree.cmd`. Preserve the package layout.
The runner must support OCR, keyboard input and native clipboard commands.
No application account, HTTP service or external database is required.

Configure zero failed-test reruns and disable previous-click retries in the
suite. Keep one active execution per suite and exclusive use of its Windows
input session. A distinct suite ID does not establish device isolation.
Full suite settings are not exported here because their writable schema and
complete values have not been independently established. Do not pass an
unverified settings object to the CLI.

## Cases and fixtures

The filenames are stable case identities; YAML UUIDs preserve the corresponding
saved identities. When adopting these cases in a different suite, remove the
original suite's UUIDs from your copy before creating your own saved objects.
The fixed rule filenames are invoked directly by the cases. Keep all rules
together when validating, including any nested dependencies.

Each case copies the package's synthetic two-node document into its own
GUID-named Windows temp directory. The SQLite output and temporary SVG loader
cache belong to the same invocation. Successful cleanup closes the owned app,
checks the original fixture digest, removes the three exact files, then removes
the empty directory. It does not reset the portable profile or delete another
case's data. Preserve an interrupted invocation's exact paths and evidence;
resolve its owned state before another run.

## Validation and execution

Use `@testrigor/testrigor-cli` version `3.0.0` and Node `22.15.0` or the runtime
supported by that pinned CLI. Read your designated credential privately into
`TESTRIGOR_API_KEY` for the CLI process only. Do not place the token in command
arguments or change a global default suite. Supply your suite ID explicitly.

From the repository root, validate the complete local inputs:

```bash
testrigor test-suite validate-syntax "$CHERRYTREE_SUITE_ID" \
  --test-cases-path 'e2e/test-cases/*.yaml' \
  --rules-path 'e2e/rules/*.txt'
```

Cloud execution and saved-content changes require the suite owner's approval.
An ordinary file-bearing run may persist supplied inputs; verify its scope
against your approved mutation boundary. Do not use `--explicit-mutations`
as a routine development flag. It can replace the saved root content.

For reliability, freeze cases, rules, application, runner and settings, then
verify three consecutive complete primary-suite executions with exact case and
flow identities, no failures, skips or unresolved warnings, and verified
cleanup. Selected development passes cannot substitute for the full scope.

Before any root replacement, preserve a scoped backup, obtain explicit
replacement approval, quiesce other clients and remove all explicit or inherited
branch, commit and filter context. A complete unfiltered synchronization must
both pass execution and independently match the intended saved manifest.
Keep any inaccessible settings or restoration limits explicit.

Development used the existing MCP execution helper; JUnit and CLI test exits
do not apply to those development runs. The authoritative root synchronization
used the CLI and produced JUnit for all three cases, with its missing exit
capture recorded separately. Saved content matched the intended execution text
and metadata after accounting for terminal-newline removal and referenced-rule
label propagation. No CI workflow or automatic dispatch is enabled by these
local files.
