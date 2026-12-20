---
name: write-task-description
description: Write the description of a Task or a Bug in the team's house style, lean, context first, and no heavier than the work demands. Use whenever someone wants to draft, write or tidy up the body of a Task or Bug, phrased as "write a task description for", "draft a task for this", "write up this bug", "turn this into a task", "describe this item" or "clean up this description". It produces the description body only. For a user-facing Story, or when the person mainly wants acceptance criteria, use write-acceptance-criteria instead.
---

# Write task or bug description

Write the **description body** of a **Task** or a **Bug** so a developer can pick it up and know what to do and why,
without asking. Lean, context first, and no heavier than the work demands. Most good descriptions are a few
sentences plus a short list: resist padding a simple task into a full user story.

Read the house style first: the file the project's CLAUDE.md or AGENTS.md names, or
`${CLAUDE_PLUGIN_ROOT}/modules/planning/house-style.md`. Its markup rules win over the examples here. Calibration examples for each
shape are in `reference/examples.md`; read them before drafting.

> Scope. This skill writes Task and Bug descriptions. For a Story's Given/When/Then contract, use
> `write-acceptance-criteria`.

## Choose the shape (the lightest that fully conveys the work)

Walk top to bottom and stop at the first shape that fits.

```
Is it a defect (something already built behaves wrong)?
|
+- YES -> BUG shape: reproducible symptom + trigger condition + affected surface,
|         OR a link to the source of truth (crash report, dashboard, log query) + one-line summary.
|
+- NO  -> It is a TASK. Does it produce or consume data, cross into another system,
          or add observable behaviour worth pinning?
          |
          +- NO  -> LEAN shape: context or why (1-2 sentences), then the ask, then optional bullets.
          |         (config change, credential rotation, data fix, spike, proof of concept, chore.)
          |
          +- YES -> STRUCTURED shape: As / I want / So that + Notes + (scenarios or fields).
                    For anything heavy on acceptance criteria, write the frame here and leave the
                    Given/When/Then detail to write-acceptance-criteria.
```

### An item raised from a finding describes the capability, not the finding

When the work comes from a defect report, investigation, alert, scan, load test or known-issue entry, write the item as
the capability the system should have once the work is done. The investigation's framing is the most common way an
item goes wrong: the title names the defect, the opening is a measurement, the scenarios assert the fix.

- **The title names the capability** in plain words: no tracker id, incident name or symptom.
- **`I want` is the capability.** Scenarios assert behaviour a tester observes, never the absence of the bug or the
  numbers that exposed it.
- **Write the scenarios as if the feature were new:** its normal case, its edge cases (failure, retry, limits) and what
  the user or operator sees in each. Leave out how it is broken today.
- **Each scenario names a behaviour, not a target number.** A number appears only as a limit the feature must keep
  ("stays under about 5 reads a second").
- **Scenarios are only the behaviour being built.** A load test, a soak on a test environment or any other
  verification activity is not a scenario: put it in Notes or Technical detail.
- **The evidence goes last:** measurements, logs, root cause and the originating reference sit in Technical detail or a
  comment.
- A Bug that reproduces a symptom keeps the BUG shape; this rule is for Tasks and Stories born from a finding.
- **Test:** a reader who never saw the investigation understands what is being built from the title and scenarios
  alone.

### 1. LEAN shape (most Tasks)

State the **context or why first**, then **the ask**. Add a short bullet list only when there are discrete sub-points
or considerations.

- Lead with the problem or the need: *"The orders dashboard did not show the drop in orders during last week's
  outage."*
- Then the ask: *"Make the dashboard report accurately, and alert when volumes drop below normal."*
- Bullets carry the discrete pieces of work or the constraints, not narrative.

### 2. BUG shape

Give the developer what they need to reproduce and locate it.

- **Describe the symptom with its exact trigger:** the toggle, state or input, and the step where it goes wrong,
  written as a reproduction: *"With the guest checkout toggle on, a new customer who completes the address step is sent
  back to the first step, with the email field locked."*
- **Or link the source of truth** when another tool owns the detail (a crash report, an error group, a dashboard, a
  log query), plus a one-line summary and *when it started*: *"New mobile crash since Thursday the 17th"* and the link.
- **Name the affected surface:** platform, browser, environment (*"one mobile browser only"*, *"the test environment"*).
- A one-line acceptance line is fine when the fix is obvious: *"Done when the events table can be queried and every
  day since the 1st is present."*

### 3. STRUCTURED shape (data, reporting, integration or behavioural Tasks)

Borrow the story frame when there is a real consumer.

- **`As <actor>` / `I want <capability>` / `So that <reason>`.** The actor is often a **system or an outside party**
  (`As the billing service`, `As the finance team`, `As a data partner`), not only an end user.
- **Notes:** a bullet list carrying constraints, deadlines, where to find things (the password manager entry, the
  endpoint), what to **ignore**, out of scope, and coordination.
- **Scenarios:** `**Scenario: <name>**` with Given / When / Then blocks, each block one atomic rule. If there are more
  than a couple of simple blocks, write the frame and Notes here and leave the acceptance criteria to
  `write-acceptance-criteria` rather than duplicating its method.
- **Fields required:** for data extracts, list the fields grouped under bold sub-labels (**Customer**, **Order**,
  **Payment**).
- **Example:** a concrete value, format or filename so there is no ambiguity.

## Title

Short: match real items, not a commit message.

- **Aim for 4 to 8 words.** A noun phrase (`Monthly order metrics`) or a short imperative (`Review function
  permissions for public URLs`, `Update the allow list for the partner crawler`).
- **Bugs state the broken thing plainly:** `Help links are broken`, `New mobile crash since Thursday the 17th`. Put
  when or where in the title when it helps locate it.
- **Do not stuff the title.** No API identifiers, resource counts, region parentheticals or `X and Y` compounds:
  those belong in the body.

## Match the source, do not embellish

The output is accurate and well structured but louder and longer than the real item: that is the most common failure.

- **Match the length of the input.** If the brief is two links and a sentence, the item is two links and a sentence.
  Do not add a scene-setting paragraph, and do not restate the ask in both prose and bullets.
- **Keep clipped fragments** (`Include lastPaymentAt`, `Customer count about 5k lower`) rather than expanding them into
  full sentences.
- **Say each thing once.** If a list or a quote carries the detail, do not add a sentence that restates it. A one-line
  why is warranted only when it adds the reason, not a paraphrase of the what.
- **Do not add scaffolding the source lacks.** No invented section labels over a short flat list. Use a bold sub-label
  only for genuinely distinct groups.
- **Do not invent facts, scope or relationships:** no added product names, inferred partnerships, reinterpreted
  direction or procedural steps the source did not state.
- **Do not add acceptance criteria the item did not come with.** A one-line acceptance line only when the source
  implies it.
- **Preserve the source verbatim when the source is the content:**
  - A forwarded outside request stays an italic quote; do not paraphrase it away.
  - A machine-generated event or alert is pasted with its fields under a bold **Event data** label so it stays
    searchable; do not re-narrate it.
  - **Keep named people named:** "Talk to <name> first", not "coordinate with the data lead".

## Conventions

- Markup comes from the house style. The default: `-` bullets, `**bold**` section labels, no `#` headings inside a
  description.
- **Link the real source inline:** dashboards, documents, endpoints, the password manager entry, the crash report. A
  bug or a credentials task without its link is incomplete.
- **Why before what.** Open with the reason or the problem, then the action.
- **Call out deadlines and priority in bold:** *"**Prioritise the data that is easiest to get**"*, *"We need this by
  Friday"*.
- **Name who to coordinate with:** *"Speak with <name> before starting"*.
- **Tone:** direct, practical, concise. First person or imperative. Brevity over grammar when it helps.

## Where the technical detail goes

The ask and the scenarios are the item. File paths, line numbers, query output, reproduction commands and
root-cause tracing are supporting evidence and go **last**, under a **Technical detail** label, collapsed when the
tracker can collapse a section, so a reader who only needs to know what is being delivered never scrolls past them.

Order: context or why, then the scenarios, then Technical detail.

Some trackers render braces, underscores or other characters as markup. When a code fragment does not survive the
tracker's renderer, cite `file:line` instead of pasting it.

## Workflow

1. **Classify:** Bug or Task, and which shape (the tree above).
2. **Open with context or why:** what is wrong (bug) or what is needed and why it matters (task).
3. **State the ask or the expected outcome** in one line.
4. **Add Notes** for constraints, deadlines, out of scope, coordination and where to find things, only if there is
   something to say.
5. **For structured items,** add the As / I want / So that frame and either scenarios or fields required; leave heavy
   acceptance criteria to `write-acceptance-criteria`.
6. **For bugs,** make sure there is a reproduction (trigger and surface) or a source link, and say when it started.
7. **Link the real sources,** follow the house markup, and **keep it as short as it can be** while staying
   unambiguous.
8. **Estimate** (Tasks only; Bugs carry no points unless the house style says otherwise). Run `estimate-story-points`
   on the draft and append its proposal below the draft.

## Do not

- **Pad.** Do not force a config change, data fix or chore into a full As / I want / So that story.
- **Invent Given/When/Then** where there is no observable behaviour (a credential rotation, a data repair, a proof of
  concept). Context, ask and Notes is the right shape.
- **Ship a bug with no reproduction and no link.**
- **Bury a deadline, an out-of-scope note or a coordination dependency** in prose: surface it in Notes, deadlines and
  priority in bold.
- **Duplicate the acceptance-criteria method.** For behaviour-heavy work, write the frame and hand off.
- **Leave the So that generic** (`So that it works`): state the real reason.
- **Frame an item raised from a finding as the finding.**
- **Write the title as a sentence or a commit message.**
- **Embellish:** match the source's length and clipped register.
- **Genericise named people** or paraphrase a forwarded request or a machine event dump.

## Self-check before handing over

- [ ] Title is 4 to 8 words, a noun phrase or short imperative, with no identifiers, counts, regions or `X and Y`.
- [ ] Length and register match the source: no padding, no ask stated twice, fragments kept, nothing invented, named
      people and forwarded requests or event dumps preserved.
- [ ] Shape matches complexity (lean, bug or structured), nothing heavier than needed.
- [ ] Context or why comes before the ask.
- [ ] Bug: reproducible (trigger and surface) or linked to its source; when it started and the affected platform or
      environment named.
- [ ] Markup follows the house style.
- [ ] Deadlines, out of scope, coordination and where to find things are in Notes, deadlines and priority in bold.
- [ ] Real links included.
- [ ] Structured items: As / I want / So that with a real So that; heavy acceptance criteria handed off.
- [ ] Technical detail last.
- [ ] As short as possible without losing anything the developer needs.

To grade a draft against these rules, use `reference/rubric.md`.
