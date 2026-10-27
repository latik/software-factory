# How a change is reviewed

Read before reviewing a diff, a branch or a merge request.
Binding context is the constitution in its two parts (`docs/constitution.md` in
this package, the product's in `.specify/memory/constitution.md`) and the
project's conventions; this file says what a review looks at, in what order,
and what is worth saying. What each pass means in this project — its
invariants, its failure shapes, its base branch — is `.factory/review.md`.

A review does not approve. Principle VIII is explicit: the gates are the only
mandatory approval, and every escape found in production becomes a new gate
before it becomes a fix. A review raises findings; the project's gates and CI
decide whether the change may land. A reviewer that found nothing says so in one
line rather than inventing a finding to justify the pass.

## The passes, in order

**1 · Constitution.** Does the change break an invariant of the product's
part, or widen a contract the product's part says needs an ADR first? The
invariants are listed in `.factory/review.md`. Any of these is Important by
definition — they are the invariants the whole design rests on.

**2 · Specification.** Does the diff do what `specs/NNN-topic/spec.md` says, no less
and no more? Behaviour that no spec describes is a defect regardless of test
results (I, X). Scope creep hides best in "while I was in there" — name it when
you see it, and send the idea to `specs/BACKLOG.md` instead.

**3 · Plan.** Does the implementation match `plan.md`, and where it diverges,
is the divergence deliberate and better? An undocumented divergence is a finding
even when the code is good: the next session reads the plan, not the diff.

**4 · Correctness.** Boundaries, empty and single-element cases, concurrent
writes to the same row, partial failure halfway through a pipeline, and the
failure shapes `.factory/review.md` names for this product.
A finding here carries a concrete failure scenario — inputs or state, and the
wrong output or crash that follows. Without one it is a guess, and guesses cost
more to read than they save.

**5 · Isolation and security.** Can a request reach data that is not its
caller's? Are secrets out of the diff, out of logs and out of error payloads?
Does a new egress appear that nothing declares? `.factory/review.md` names
what isolation means here.

**6 · Operability.** Does a failure here page us before a user notices, or
after? Is the error legible to the person who will read it at night? Does the
change make rollback less safe? Does a new background job have a timeout and a
bound on retries?

**7 · Conventions.** Prose comments, non-English identifiers or logs, bare
TODOs, files in the repository root. These are real but cheap: the gates catch
them, so mention them only when a gate cannot.

## Severity

**Important** — the change is wrong, unsafe, or violates the constitution: data
can leak to the wrong caller, an invariant of the product's part breaks, the
diff does something the spec does not describe, or a plausible input produces a
wrong result. Every Important finding states the failure scenario.

**Nit** — style, naming, a clearer shape, a test worth adding. Say it once,
briefly, and never more than a handful per review; a long tail of nits buries
the one finding that mattered.

Rank Important first. If a review has no Important findings, say that in its
first line so the nits are read as nits.

## What a review does not do

It does not restate the diff. It does not praise. It does not propose a
rewrite because another shape would have been nicer. It does not file a finding
it cannot tie to a line and a consequence. And it does not weaken a test to make
a change pass — when a fix is reviewed, the test that proves the bug is the part
that must not have moved.
