# Planning

A part of Trampo a team can take on its own, without the core. It drafts the work before anyone builds it, and creates
nothing: every draft is shown to a person, and putting it in a tracker is a separate step that person approves.

## What it is

- **write-epic:** breaks a plan or an investigation into an epic body (why, goals, done when) and a list of vertical
  slices, each with a type, points and what it waits on.
- **write-task-description:** the description of a Task or a Bug, in the lightest shape that conveys the work.
- **write-acceptance-criteria:** Given / When / Then criteria for a story, LEAN by default and FULL where money,
  decisions about people, regulated output, personal data or another system are involved.
- **estimate-story-points:** a proposed size from the item's text, with a 5 meaning "split it" and the split lines to
  do so. The other three call it at their sizing step.

## The team's house style

Item types, the point scale, the planning window, markup and the team's reference items live in one file.
`house-style.md` here is the default. To change it, copy it into the project, edit it, and name the copy in the
project's CLAUDE.md or AGENTS.md, for example `House style for work items: docs/house-style.md`. The team's file wins
over the default and over the skills.

## Install it

It ships in the `trampo` plugin and needs nothing else: no workspace, no slot, no mode. Its skills work in any
project once the plugin is installed.

```bash
claude plugin marketplace add trampo-framework/trampo
claude plugin install trampo@trampo
```

## With the rest of Trampo

Trampo's modes call these skills as required steps where they draft or size work, and declare this part as a dependency. The
drafts still go into the tracker through those modes, behind their approval gates.

## What it leaves out

It never calls a tracker. Creating items, setting their size and linking them is whoever called the skill, after a
person's yes.
