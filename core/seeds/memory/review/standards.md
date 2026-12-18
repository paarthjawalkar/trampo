# Review standards

The team's own standards a review checks every change against. A finding that breaks one cites its id at the start
of its body (`std-01: ...`) and takes the standard's severity when it names one. A standard is added when a person
agrees to it, often from an accepted candidate in `memory/review/lessons.md`.

    ## std-01 <the rule, in one line>
    **Why:** what goes wrong when it is broken.
    **Evidence:** how often findings of this class were raised, and what people did with them.
    **Applies to:** the paths or kinds of change it covers.
    **Severity:** the severity a finding under it takes, or the rubric's.
    **How to apply:** what a reviewer looks for.

## std-01 A comment says why, never what (seed)
**Why:** a comment that restates the code rots: the next edit changes the logic and leaves the prose asserting the old behaviour.
**Evidence:** none yet; the team records how often findings under it are raised and kept.
**Applies to:** every changed or added comment.
**Severity:** the rubric's.
**How to apply:** default to no comment; keep one only for a constraint, a partner's documented behaviour or a race being defended, in one line, which may name the runbook section that holds the rest. Flag change narration and any comment that restates a condition. When an edit falsifies a comment, fix or delete it in the same edit. A fact about the running system does not belong in the code: a measured limit, a timing, a size, what a dependency does, how local differs from deployed, and the reason a limit has its value. It is recorded the way the mode records runbook facts (`modes/card.md`, close-out item 6: staged in `sessions/<item>/runbooks/<system>.md` and promoted to `runbooks/systems/<system>.md`; with no `runbooks/` folder, kept under the close-out). A fact about how the team works goes in the mode or the runbook flow. API documentation a generator or a public interface reads stays where its tools read it.

## std-02 A secret never enters the diff, a log or a message (seed)
**Why:** a secret committed or logged is exposed to everyone who can read the history, and rotating it is the only repair.
**Evidence:** none yet; the team records how often findings under it are raised and kept.
**Applies to:** every changed file, including fixtures, examples, tests and logging.
**Severity:** BLOCKER
**How to apply:** look for keys, tokens, passwords and connection strings written as literals, and for code that prints or posts one. Name the variable, never the value. A secret belongs in the environment or the secret store.

## std-03 Sign-in and access checks hold on every path (seed)
**Why:** one path that skips the check opens the data behind it to anyone who finds that path.
**Evidence:** none yet; the team records how often findings under it are raised and kept.
**Applies to:** sign-in, sessions, tokens, permissions and any handler that reads or changes a person's data.
**Severity:** BLOCKER
**How to apply:** trace each entry point to the check. Flag a check made only in the caller, an id taken from the request without an owner test, and a failure that falls through to access.

## std-04 Untrusted input is checked at the boundary (seed)
**Why:** input the code trusts becomes an injection, a path escape or a crash for whoever sends the worst value.
**Evidence:** none yet; the team records how often findings under it are raised and kept.
**Applies to:** request bodies, query strings, headers, files, environment values and anything read from another system.
**Severity:** BLOCKER
**How to apply:** find where the input is first used and check it is validated there, with queries parameterised, paths confined and output escaped. Name the input that breaks it.

## std-05 Money is exact, applied once and traceable (seed)
**Why:** a rounding error, a repeated charge or an unrecorded movement is a loss that is found late and argued over.
**Evidence:** none yet; the team records how often findings under it are raised and kept.
**Applies to:** amounts, fees, refunds, balances and any retry of a call that moves money.
**Severity:** BLOCKER
**How to apply:** flag floating point amounts, rounding with no stated direction, a retry with no idempotency key and a movement with no record of who, when and why.

## std-06 The change does what it claims at its edges (seed)
**Why:** most defects sit at the empty, the largest, the repeated and the concurrent case, not in the middle.
**Evidence:** none yet; the team records how often findings under it are raised and kept.
**Applies to:** every changed branch, loop and boundary.
**Severity:** MAJOR
**How to apply:** walk empty, one, many, missing and repeated input through the change and name the input that gives a wrong result.

## std-07 An error is handled or passed on, never swallowed (seed)
**Why:** a swallowed error turns a visible failure into wrong data nobody notices.
**Evidence:** none yet; the team records how often findings under it are raised and kept.
**Applies to:** every try, catch, rescue and returned error code in changed code.
**Severity:** MAJOR
**How to apply:** flag an empty handler, a catch-all that returns success, and a failure with no way for the caller or a person to know. Handle it where something can be done about it.

## std-08 Each changed branch has a test that would fail without it (seed)
**Why:** an untested branch is only a hope, and the next edit breaks it with nothing to say so.
**Evidence:** none yet; the team records how often findings under it are raised and kept.
**Applies to:** every added or changed branch of logic.
**Severity:** MAJOR
**How to apply:** match each changed branch to a test that fails when the branch is removed or inverted. Name the branch with none.

## std-09 Structural choices follow the code principles, in their order (seed)
**Why:** principles pull against each other, and without an order the loudest one wins.
**Evidence:** none yet; the team records how often findings under it are raised and kept.
**Applies to:** new modules, abstractions, interfaces and duplicated code.
**Severity:** MINOR
**How to apply:** the order is safety first, then YAGNI, Occam's Razor, SOLID, DRY, Miller's Law, as set out in `/trampo-practices:code-principles`; read it, do not restate it. Cite the one or two that drive the finding.
