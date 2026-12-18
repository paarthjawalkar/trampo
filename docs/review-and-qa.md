# Review and QA: the recommended setup

This is for a team that ships code written, reviewed and checked by agents, and wants one recommended setup for the whole chain from the card to the watch after release. It comes in two tiers: **solo** (one person, or a few, who read most changes themselves) and **team** (several people review code and release on a rhythm). The tiers are a recommendation today: the settings that already exist, such as `push-proof`, are set by hand in `workspace.yaml`. T136 has setup suggest the tier and every tier-dependent setting, and the person accepts or edits each one.

The order of goals is **security, then quality, then velocity**. When two pull against each other, the earlier one wins.

The numbers come from one team's review agent and QA process in daily use, read from its records on 2026-12-18. A rate carries its sample size (`n=`), a comparison without one says so, and a pattern seen once says so. Nothing here names a company, a system, a person or an incident.

The chain is partly built. The Status column says which rows exist today (`built:` and the file that implements it) and which slice of the 0.11 release builds the rest (`planned:`). The slices are listed in `ROADMAP.md`.

## Rules that hold in every tier

1. A security finding is never suppressed by the learning loop, never dismissed by an agent, and always reaches a person.
2. No velocity setting relaxes a security check. A cost cap, a latency target or skipping review on small changes never switches the security pass off.
3. Every tier-dependent setting is a suggestion that setup makes and a person accepts or edits.
4. Every change that goes out was reviewed and proven at the exact commit that ships.

Rule 1 is already in the code: the review agent never proposes a suppression for a security class and never drops, downgrades or caps a security finding (`core/scripts/review_agent.py`).

## The chain

| Stage | Solo | Team | Evidence | Status |
| --- | --- | --- | --- | --- |
| card intake | intake gate in the card mode; `card-check: log` writes a gap to the push log | the same gate; `card-check: block` refuses the push and the dispatch of a card with a gap (T137) | none yet | built: `core/scripts/card_check.py` |
| self review | one self review before the push, recorded as a line in the findings file | the same, plus a second independent review on large or exposed changes; a record that proves it ran (T132) | none yet (one uncontrolled before and after: 0.60 to 0.45 findings per change) | built: `modules/mode-card/seeds/modes/card.md` |
| QA | an independent helper writes the report; a verdict at the shipped commit | the same, with the helper's inputs and session recorded and a mutation check on money, security and personal data (T132) | seen once: independent QA broke a personal-data filter that five review rounds had confirmed | built: `core/scripts/event.py` |
| push | `push-proof: log` writes a push with no proof to a log | `push-proof: block` refuses it and names the missing proof (record checks from T132) | none yet | built: `core/scripts/pushcheck.py` |
| review agent | single pass, plus the security pass; reads the item's QA report, the CI result and the touched systems' runbooks, and a head with no QA proof is a MAJOR finding (T131, built) | the same, with three finders and a verifier and a daily cost cap (T134) | precision 0.95 (n=2,136) live, 0.85 (n=853) on the old reviewer, ignored findings left out | built: `core/scripts/review_agent.py` |
| release gate | a person signs every item at its commit; a Green item also passes three checks at the head | the same | none yet | built: `core/scripts/release_gate.py` |
| watch after release | the monitor watches 24 h (T135) | +1 h, +3 h, +24 h, then daily to day 7; a failure drafts a revert (T135) | n=617 changes watched, 8% ended incomplete | built: `modules/mode-agents/skills/release-monitor` |
| learning (labels and measures) | label check weekly, ad hoc suggested for a new team; ignored share and escapes in the report (T133) | the same; a shared export a person submits (T133) | seen once: 5 learning batches rejected for wrong links | built: `core/scripts/event.py` |

## Stage by stage

**Card intake.** The card mode's intake gate asks for a premise check, a goal list of small slices, a map from each requirement to a test, readiness answers, a rollback class and one inherited claim re-run. T137 adds three things to it: each slice states 3 to 5 criteria and an expected size, and a slice expected over about 200 changed lines outside tests is split before slice one; a misuse table (who could misuse the rule, the input they control, what the code must refuse, each row with its test) beside the path table when the card touches a gate, an approval, a sandbox, a path check or untrusted input; and each criterion names its test, with the plan check listing every input the item reads and flagging any input no criterion covers. The card check (`core/scripts/card_check.py`) reads those tables and returns PASS, or at most three gaps, each with who must answer and the one question to ask; readiness collects the questions in one ask. `hooks: card-check` is `log` by default, which writes a push with the check not PASS to the push log, and `block` refuses the push and the dispatch naming the gaps. Tagging each review finding as a criterion gap or a criterion miss is not part of it; it comes with the measures in T133. No number rests on this stage yet.

**Self review.** Today the implementer runs a code review on the whole diff before the push, checks it against the team's review standards, and records findings. A second independent self review is asked for over 400 changed lines or on a personal-data or agent-control answer. It is an instruction, and nothing records that it ran. Findings per change went from 0.60 to 0.45 and MAJOR findings from 0.16 to 0.09 after the self check was introduced, which is not a controlled comparison. T132 makes the self review write a record (head, that it ran, the files it read, its findings), and a self review that read no file is recorded as not run.

**QA.** Today an independent helper gets the criteria, the diff, the runbooks and tools, tries to break the change, and writes a pass heading naming the commit with one final verdict line (PASS, FAIL or CANNOT-VERIFY). Closing an item refuses anything but a PASS, and a skip needs an approver's yes. Independence is a rule and is not yet checked. T132 records what the helper was given and the session that wrote the report, flags a report written in the implementer's own session, and requires that a test guarding a fixed defect, or an item marked security, money or personal data, fails when the guarded behaviour is removed. A mutation that did not apply counts as no proof. The one number: independent QA broke a personal-data filter that five review rounds had confirmed (seen once).

**Push.** Today `push-proof` is `log` by default: a push with no QA pass heading at its head is written to the card's push log, and only `block` refuses it. The recommendation is `log` for solo and `block` for team. T132 adds the self review and QA records the block checks, and a push missing either is refused with the missing proof named. No number rests on this stage yet.

**Review agent.** Today one worker reviews each head, a tick checks every finding against the evidence rules and posts at most 12, worst first, and a security pass runs on marked areas. The first 10 reviews post a summary only. Precision (fixed or accepted, over those and rejected, ignored left out) was 0.85 (n=853) on the old reviewer and 0.95 (n=2,136) live. The share of findings ignored fell from 46% to 12%. MINOR findings are fixed as often as MAJOR ones: precision 0.948 against 0.94, ignored 12% against 13%, so MINOR is worth posting. T131 is built: when an item names the change (through a hand-over record or a run ledger row), the worker is handed the last QA pass of that item (its head and verdict line, and the pass cut to 4,000 characters), the CI result the code host lists for the head, and the system runbooks of the systems the diff touches (cut to 3,000 characters each, at most 5), each inside a fence marked as data written by others, and an input that is not there is named as missing. In code, before anything is posted, a head whose QA report has no PASS naming that exact head (a pass for an earlier head, a last verdict of FAIL, CANNOT-VERIFY or SKIPPED, or no report) becomes one MAJOR finding "no QA proof at <head>", outside the post cap and the ranking, never held with the first reviews, and never a security finding. Acceptance criteria are not machine-readable, so the per-criterion check is the worker's: it raises a MAJOR finding for each criterion it cannot find proven in the pass at the head. A change no item names is reviewed as before, and its summary says that no verification evidence was read. T134 adds the team-tier reviewer: three finders (general, failure paths, contracts) and the security pass, then a verifier. In one comparison against a single reviewer it confirmed 74 issues against 44 with about half the noise, at 10.30 against 1.37 USD per change and 8.7 minutes per review. Its live fix rate was 85% for a narrow verifier against 52% for the lens arm, at 1.8 times the cost. The solo tier runs the single pass. A daily cost cap sends later reviews that day to the single pass, and the security pass always still runs.

**Release gate.** Today a person signs every item, whatever its colour, and the signature is bound to the commit and a digest of the change. A Green item also needs three checks at the head: tests pass, a review agent finished a review at exactly that head with no open finding, and the test-environment proof names the head. A failed check raises the item to Amber. Zero open findings with no finished review fails the review check, and an approval on the code host does not stand in for a review. No number rests on this stage yet.

**Watch after release.** Today the release monitor reads each released item's health checks, records WATCHING, PASS or FAIL, and posts only a FAIL. A system with no checks is a FAIL. T135 sets the schedule by tier (solo 24 h; team +1 h, +3 h, +24 h, then daily to day 7), drafts a revert for a person to merge or not when a watch fails, and makes every escape or failure end in a named check: a new test, a runbook check, a review check, an external alert or monitor, or "no check can hold it" with the reason. Every alert names its action, an alert with no action in `alert_action_hours` (24 by default) goes to the approver, and a check with 3 false alarms in 30 days is proposed for a fix or removal, never a security check without a person. The reference team watched 617 changes this way, and 8% ended incomplete.

**Learning (labels and measures).** Today every finding gets an outcome label, the report prints precision with a band and "too few to read" below 20 known outcomes, a daily pass proposes checks, suppressions and standards from classes of at least 10 findings, and a held-out set with a judge tests a changed reviewer. Nothing is applied without a person. T133 prints the ignored share beside precision, adds the label check (10 inferred labels shown at random to a person to confirm or correct, daily, weekly, monthly or ad hoc, with ad hoc suggested for a new team), records escapes against the review and QA of the change that shipped them, and lets a person share an anonymous export by hand. T136 has setup ask four questions (reviewers, budget, what the code handles, release rhythm) and propose every setting in one table with estimated costs, then compares measured cost with the estimate after 30 finished reviews.

## What did not work

These are why the measures in T133 exist.

- **Past findings given back to the reviewer as prompt lessons.** They caught 1 of 84 later fixed findings, so the practice was stopped. Lessons now become checks, suppressions or standards a person accepts.
- **Inferred labels.** "Fixed" meant that a later commit touched the cited line, and 5 learning batches were rejected for wrong links. A label can be wrong, so a person checks a sample.
- **A self check that failed to start was recorded as a pass.** A record of "ran" has to show what was read. T132 records the files read and marks a review that read none as not run.
- **A replay gate that holds good batches.** At about 210 USD per run of 33 changes, about 56% of harmless batches were expected to be held by noise alone. A change to the reviewer is kept only when it beats the noise of two runs on both judges, never on agreement alone.

## How it improves over time

The report is the instrument. It prints:

- precision, with the share of findings ignored beside it, because precision leaves ignored findings out (46% ignored on the old reviewer, 12% live);
- the label agreement from the label check, at the cadence the team chose;
- escapes per stage: a failed watch, or a fix within 14 days that touches the lines a change touched, counted against that change's review and QA;
- the measured cost per review against the estimate.

A person can run the share command (T133) to write an anonymous export (precision band, ignored share, label agreement, QA verdicts, gate refusals per check, escapes, rounds, minutes and cost per review) and open a prefilled issue form. The person reads all of it and submits it by hand, and nothing is sent without that.
