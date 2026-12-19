# Self review: <item>

<Written by the implementer before every push, and by the helper of the second self review for its own section. One section
per run, appended; earlier runs stay. The head is the commit's full hash as `git rev-parse HEAD` prints it. `Read:` names
the files the review read, on its line or as bullets under it. A section whose `Read:` names no file is not run, whatever
its last line says. The last line of a section is exactly `Self review: ran` or `Self review: not run, <reason>`, at the
start of the line. The push proof reads the head of the last section that ran.>

## Self review <n>, <time UTC>, base <commit> head <full commit hash>

Read: <the files read, comma separated>

Findings: <one line per item that applies: pass, not applicable with why, or fixed; each finding with its verdict, `fixed <commit>`, `refuted (<evidence>)` or `asked`>

Self review: <ran | not run, <reason>>
