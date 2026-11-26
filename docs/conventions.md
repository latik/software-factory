# Conventions the factory holds

Rules that gate every commit, human-written and AI-generated alike. The project
adds its own in its conventions document; these it does not restate.

## Comments

1. **No prose comments in code.** Do not narrate what the code does, do not
   restate the obvious, do not leave commentary, rationale essays or changelog
   notes inline. The code and its tests are the description.
2. **If a comment is unavoidable, write it in English.** No exceptions,
   regardless of the language used in product content, UI strings or docs.
3. A comment is only justified for a non-obvious *why* that names where it is
   written down, or a public contract line above a docblock's tags. A why is a
   workaround, a spec constraint or an intentional deviation. Where it is written
   down is a decision `(010 D-793)` or `(011 D-decision-by-branch-1)`, a spec `(042)`, or a spec's requirement,
   story or file `(052 FR-11)`, `(052 contracts/walk.md)`. It may also be an ADR
   `(ADR-0039)` or a tracker issue `TODO(#41)`. A why with nowhere to point gets a
   decision in the spec's `research.md` first.
4. Keep it to one line where possible. Multi-paragraph explanation belongs in
   `docs/`, not in a source file.
5. No commented-out code. Git history is the archive.
6. No TODO/FIXME without a tracker reference (`TODO(#123):`).

Rules 1, 2, 3, 4 and 6 are the comment gate, `bin/comments_guard.py`, over the
lines a change adds, in the files `.factory/comments.json` declares. `judged`
names the files whose comments start with `//` or `/*`. `hash` names those whose
comments start with `#`, outside a heredoc whose word follows `<<` and a
triple-quoted string.
Rule 3 is judged by its source, not by its wording. Rule 5 stays with review.
The gate command reads every tracked line. In a project whose tree is older than
the gate, it reads the lines added since the tag `.factory/comments.json` names
as `since`.

```
// bad — prose, and in the wrong language
// Повторяет запрос, потому что сервер иногда закрывает соединение...

// bad — a why with no source
// The server drops idle connections, so retry once.

// good — non-obvious why, English, one line, its source
// The server drops idle connections, so retry once (005 D-48).
```

## Language

- **Code, comments, commit messages, identifiers, log messages:** English.
- **User-facing strings** live in translation catalogs, never in code; which
  catalogs and in which order is the project's.
- **Documentation** is written in the language the project chose for it.

## Writing

These rules bind the factory's own documents: `CLAUDE.md`, `docs/` without the
constitution, and the skills the factory wrote. A project's documents are the
project's.

1. **A sentence has at most 25 words.** `tests/writing_check.py` refuses a longer
   one. Inline code and a link count as one word.
2. **A procedure's sentence has at most 20 words.** A machine cannot tell a
   procedure from a description, so a reader judges this.
3. **One instruction per sentence.**
4. **The active voice** in a procedure, and wherever the actor is known.
5. **One term for one concept, and one meaning for one term.**
6. **No cluster of more than three nouns.**

Rule 1 is the gate. Rules 2 to 6 stay with review. The rules come from ASD-STE100
Issue 9, the Simplified Technical English standard. The factory takes some of the
standard's rules and none of its dictionary, and claims no conformance.

## Specification-driven development

Code is written from specifications, never before them (github/spec-kit).

- Feature artifacts live in `specs/NNN-feature/`: `spec.md` (what and why),
  `plan.md` (how), `tasks.md`, `checklist.md`.
- Principles that outrank any specification live in the constitution: the
  factory's part (`docs/constitution.md` here) and the product's
  (`.specify/memory/constitution.md`).
- `spec.md` never names a library, a table or a framework — that is `plan.md`.
- A behaviour change without a spec change is a defect, whatever the tests say.
- `spec.md` carries a `Status` line: `Draft` until the feature's exit criterion
  runs, `Implemented` once it does, `superseded by NNN` if another feature takes
  it over.
- Feature numbers are contiguous from `001` and follow the order of work; once
  set they are permanent. A superseded feature keeps its number and gains a
  `Status: superseded by NNN` line. The directory listing is the index; no
  separate registry is maintained.
- Architecture decisions are recorded in `docs/adr/`.
