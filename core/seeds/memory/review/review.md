# Review memory: index

Standards and lessons a review checks, and classes of defect fixed before.

| File | Holds | Read trigger |
| --- | --- | --- |
| `memory/review/standards.md` | the team's review standards, each with an id a finding cites | every review |
| `memory/review/suppressions.md` | classes of finding dropped or downgraded in code, never a security one | every review; before adding a row |
| `memory/review/findings.md` | every finding on a change, with its class and whether the self review before the push caught it | every self review; when a finding is raised |
| `memory/review/lessons.md` | candidate lessons from people overruling a review agent's finding, each waiting for a person's decision | before deciding a candidate; a review checks only accepted lessons |
