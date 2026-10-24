# Walks

A walk is a browser test that checks one row of a spec's test plan, so a row is
closed by a machine where it can be and by a person only where it cannot.

- **One test per row.** Its title starts with the row's number exactly as the
  test plan prints it (`009-1`, `045-3`), followed by a space.
- **The kind is a tag.** One per walk, such as `@words` for a row that reads
  text and `@look` for one that needs a picture; which kinds exist is the
  project's.
- **A person's row is still named.** A row that needs a person is a skipped
  test in the same file, annotated `person` with its one reason, so every open
  row of a spec is named beside its walks.
- **The runner's list is the only list.** Playwright's
  `--list --reporter=json` prints every walk; `bin/walk-list.mjs <kind>…`, given
  the project's kinds, reads it on stdin and prints `<row>\t<kind>\t<reason>`
  per walk, sorted. No manifest stands beside the walks to drift from them.

Where the walks live, how they are run and what each reason may be is the
project's.
