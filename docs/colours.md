# Approval colours

Every item carries two colours: one before work starts (in) and one before release (out). They can differ, for example Amber to start and Green to release.

| Colour | Means |
| --- | --- |
| Green | No sign-off. An agent may take it. |
| Amber | A person signs at a named step. Before work the step is a spec sign-off by one person. Before release it is a release sign-off. |
| Red | Out of bounds for an agent. A person drives it. |

An item that was Amber going in and has no later grade is treated as Amber going out, so release waits for a signature. The same goes for Red.

## Where a colour comes from

`colours:` in `workspace.yaml` holds an ordered list of yes-or-no questions, seeded with a generic default a team edits. A line is `id | colours on yes | colours on no | text`. The colours are green, amber or red for both sides, or `IN:OUT`. An item's colour on each side is the highest its answers reach.

The seeded default:

| Question | Yes | No |
| --- | --- | --- |
| Does the change touch a live system? | in Green, out Amber | Green |
| Does the change alter how agents are controlled (hooks, settings, permissions, gates, credentials)? | Red | Green |
| Does the change handle personal data? | Amber | Green |
| Does the change move money? | Red | Green |
| Can the change be reverted? | Green | Amber |

Answers are strictly `yes` or `no`. Anything else, including `maybe`, a different case or an empty value, refuses the item and is never guessed. An answer for a question the list does not have refuses it too. A question the item text does not answer leaves both colours empty and the sweep posts one comment naming it. The same question is never asked twice.

Some facts raise a colour whatever the answers were: `hand-change` (a person changed a live system by hand), `open-finding` (an open finding from the review or security agent) and `failed-gate` each lift the out colour to Amber; `agent-controls` (the change alters how the agents are controlled, which includes any path `approval.py` counts as a control file) lifts both to Red. A raise never lowers a colour.

## Who writes it

- An agent writes only into an empty colour. Only a person changes a filled one. A colour only ever goes up, for an agent and a person alike.
- Each colour records who wrote it (agent or person), when, and the version of the rules that produced it. The version changes whenever the questions change.
- A colour job never edits its own rules: `workspace.yaml` is a control file.
- The record is `sessions/agents/colours/<item>.json`, where no worker may write. It is copied to the tracker's field with `tracker colour <id> <in|out> <colour> <agent|person> <rules>` where the adapter has that verb (the mock adapter does). An adapter without it keeps the record as the only copy.
- Recommended: run the sweep under a dedicated account, so the tracker's history tells agent writes from person writes.

## The sweep

    colours.py --ws W sweep --answers DIR

`DIR` holds one `<item>.json` per item, written by whoever read the item: `{"answers": {"<question id>": "yes"}, "facts": ["open-finding"], "changed": ["path"]}`. The sweep prints what it would write and writes nothing until the team sets `colours: live: on`; it stays dry for any other value. Once live, a fact that asks for more than a filled colour holds is told once and changes nothing: a person changes a filled colour.

`colours.py --ws W set ITEM in|out COLOUR` writes one colour. In a person's clone it may also raise a filled one; in an agent's clone it fills only an empty one.

## The card agent

The unattended card agent takes Green work only, the one rule, with no switch back to the 0.8 behaviour. At pickup it reads the item's In colour:

- Green: it claims the item and starts a worker.
- Amber: it leaves the item for a person and tells them once ("its In colour is Amber, and the card agent takes Green work only"). A person signs the spec and does the work in 0.9.
- No colour yet: it waits and tells a person once. The next tick after a person grades the item Green claims it. A team that never grades colours has no Green items, so its agent takes nothing.
- Red on either side, or a colour record that cannot be read: it leaves the item for the person who drives it and tells them once.

The colour is read again when a worker hands over, before anything goes out. An item a person raised to Amber or Red after the claim has its handover held: no shared commit, no test-environment deploy, no posted proof. A person is told once and the worker's files stay for a person to act on.

A person still signs every release whatever its colour. A failed Green check raises the item to Amber and asks a person.
