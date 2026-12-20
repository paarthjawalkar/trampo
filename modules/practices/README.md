# Practices

A part of Trampo a team can take on its own, without the core. Each skill is a working habit an assistant applies in
any session, with any tools.

## What it is

- **reproduce-first:** reproduce a reported bug, as a failing test where possible, before proposing a fix, and say
  how sure the reproduction is when a full one is out of reach.
- **code-principles:** apply SOLID, DRY, Occam's Razor, Miller's Law and YAGNI in a set order of priority when making
  a structural decision.
- **watch-change:** watch a change after it lands at checkpoints (1 h, 3 h and 12 h by default), polling a check the
  session writes; on an issue, fix it test first and restart the schedule. Runs on Linux and macOS.
- **grill-me:** question a plan one point at a time, each with a recommended answer, until every decision in it is
  agreed or marked open. Written after the grilling skill by Matt Pocock (MIT licence); Trampo's NOTICE file records it.

## Install it

It ships in the `trampo` plugin and needs nothing else: no workspace, no slot, no mode. Its skills work in any
project once the plugin is installed.

```bash
claude plugin marketplace add trampo-framework/trampo
claude plugin install trampo@trampo
```

## With the rest of Trampo

Trampo's modes call these skills as required steps, and declare this part as a dependency: reproduce-first where a
bug is fixed, code-principles where a fix is chosen or a build is briefed, watch-change after a change whose failures
only show over time, and grill-me when a plan is tested before its items are drafted.

## What it leaves out

It changes nothing outside the session on its own: watch-change keeps its state under `~/.claude/state/watch-change/`
(`WATCH_CHANGE_HOME` moves it), and every fix it leads to lands the way the repository already works.
