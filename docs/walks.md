# Walks

A walk is a test that checks one row of a spec's test plan. A row is closed by
a machine where it can be and by a person only where it cannot. A walk runs in
whatever test runner the project uses. For a page it is a browser test; for a
command-line project, a test that runs the built command.

- **The rows are the spec's.** A spec's test plan is the Test plan section
  of its `spec.md`, one row per line, `**NNN-k**` and what is checked.
- **One test per row.** Its title starts with the row's number exactly as the
  test plan prints it (`009-1`, `045-3`), followed by a space.
- **The kind is a tag.** One per walk, such as `@words` for a row that reads
  text and `@look` for one that needs a picture. Which kinds exist is the
  project's.
- **A person's row is still named.** A row that needs a person is a skipped
  test in the same file, annotated `person` with its one reason. Every open row
  of a spec is thus named beside its walks.
- **A command-line walk** runs the command as a user would, in a scratch
  directory. The walk checks what the command prints, its exit status and the
  files it leaves.
- **The runner's list is the only list.** Every project's list of walks prints
  `<row>\t<kind>\t<reason>` per walk, sorted. For Playwright,
  `--list --reporter=json` piped into `bin/walk-list.mjs <kind>…`, given the
  project's kinds, prints it. A project on another runner names in its stack
  profile the command that prints the same columns. No manifest stands beside
  the walks to drift from them.

Where the walks live, how they are run and what each reason may be is the
project's.
