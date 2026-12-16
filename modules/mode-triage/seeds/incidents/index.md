# Incidents

One row for every triage, including the ones that needed no action, added in the commit that ends the triage (or the
one that creates the folder). A no-action row links the report; a row with a folder links the folder.

A row's date cell is the time the triage opened, in UTC: `YYYY-MM-DDTHH:MMZ`. A report may show it in local time. On
git the push check refuses an added row that has no time or repeats a row already here, and a table re-aligned with
long runs of spaces. Rows from before the time was asked for stay as they are.

| Date | Incident | Severity | Status |
| --- | --- | --- | --- |
