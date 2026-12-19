# Self review: <item>

<Written by the implementer before every push, and by the helper of the second self review for its own section. One section
per run, appended; earlier runs stay. The head is the commit's full hash as `git rev-parse HEAD` prints it. `Read:` names
the files the review read, on its line or as bullets under it. A section whose `Read:` names no file is not run, whatever
its last line says. The last line of a section is exactly `Self review: ran` or `Self review: not run, <reason>`, at the
start of the line. Under `Findings:` each line is one item, a bullet or a plain line (an indented line continues the one
above), and every item ends in its verdict after a colon: a finding with `: fixed <commit>`, `: refuted (<evidence>)` or
`: asked`, a standard with `: pass` or `: not applicable, <why>`. With nothing found, write `Findings: none`. The push
proof reads the last section that ran: it wants its head to be the pushed commit, every item answered, and each
`fixed <commit>` in the history of the pushed head. Earlier sections are not checked.>

## Self review <n>, <time UTC>, base <commit> head <full commit hash>

Read: <the files read, comma separated>

Findings:
- <finding or standard>: <verdict>

Self review: <ran | not run, <reason>>
