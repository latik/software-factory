# How a change is reviewed

Read before reviewing a diff, a branch or a merge request.
Binding context is the constitution in its two parts (`docs/constitution.md` in
this package, the product's in `.specify/memory/constitution.md`) and the
project's conventions. This file says what a review looks at, in what order,
and what is worth saying. What each pass means in this project — its
invariants, its failure shapes, its base branch — is `.factory/review.md`.

A review does not approve. Principle VIII is explicit: the gates are the only
mandatory approval. It also says that every escape found in production becomes
a new gate before it becomes a fix. A review raises findings; the project's gates
and CI decide whether the change may land. A reviewer that found nothing says so in one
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
failure shapes `.factory/review.md` names.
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
them, so mention them only when a gate cannot. In the factory's own documents,
`conventions.md` § Writing lists what a reader judges. A finding there names the
sentence and the rule it breaks.

**8 · Design.** For every responsibility the change adds or moves: which
element holds it, and should it? The elements are whatever units the code is
built from: modules, files, functions, scripts, skills. A stack with no classes
is read the same way. A responsibility the diff only moves is read at its new
place, and the old place is checked for what was left behind. A diff with no
code gets one line. Each criteria set below asks one question per
principle; a later set is another list here.

*GRASP*

- Information Expert — does the element hold the information the responsibility needs?
- Creator — is a thing made by the element that contains, records or closely uses it?
- Controller — does one element receive a system event and hand it on, rather than the edge doing the work?
- Low Coupling — does the change add a dependency an existing path would carry?
- High Cohesion — do each element's duties still belong together?
- Polymorphism — is a variation by kind handled by branching where one seam over the variants would hold it?
- Pure Fabrication — is a responsibility that fits no domain element given an element of its own rather than forced into one?
- Indirection — does an intermediary keep two elements from knowing each other where they would otherwise both change?
- Protected Variations — is a point the code already varies at shielded so its callers do not change with it?

*SOLID*

- Single responsibility — does each element the change touches still have one reason to change?
- Open–closed — does a new variant of an existing variation land as an addition, or as an edit to every place that branches on it?
- Liskov substitution — can every implementation stand where its callers expect the abstraction, without their checking which one it is?
- Interface segregation — does a caller depend on operations it never uses, so that a change to them reaches it?
- Dependency inversion — does a stable policy depend on a detail that changes more often than it does?

A finding names the responsibility, the element that holds it (file:line), the
element that should, and the change that costs more because of it. It names the
places that change touches now and after the move. Without that change it is not
raised, as a correctness finding without its failure scenario is not. One
misplacement several principles name is one finding citing every principle
that names it. A finding that also carries a failure scenario is pass 4's: a
bug, not a choice of shape.

Polymorphism, Pure Fabrication, Indirection, Protected Variations, open–closed
and dependency inversion ask for a new element only in one case. The case is a
variation the code already has in two or more places or a spec names. A new
element here is a seam over variants, an intermediary, or an element that exists
only to hold a responsibility. A variation only imagined raises nothing. A layer
the constitution names, and, where `.factory/review.md` has a § What
simplification keeps, what it lists, is given, never a coupling to remove.

## Severity

**Important** — the change is wrong, unsafe, or violates the constitution:

- data can leak to the wrong caller;
- an invariant of the product's part breaks;
- the diff does something the spec does not describe;
- a plausible input produces a wrong result.

Every Important finding states the failure scenario.

**Nit** — style, naming, a clearer shape, a test worth adding. Say it once,
briefly, and never more than a handful per review; a long tail of nits buries
the one finding that mattered.

Rank Important first. If a review has no Important findings, say that in its
first line so the nits are read as nits.

## What a review does not do

It does not restate the diff. It does not praise. It does not propose a
rewrite because another shape would have been nicer. It does not file a finding
it cannot tie to a line and a consequence. And it does not weaken a test to make
a change pass. When a fix is reviewed, the test that proves the bug is the part
that must not have moved.
