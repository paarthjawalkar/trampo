# Review lessons

What people said when they overruled or corrected a review agent's finding. The review agent adds each one here as a
candidate and never accepts one itself: a candidate is not a standard, and no review checks against it. A person
decides each one: `accepted` (then move the lesson, rewritten as a standard with its **How to apply:** line, into the
review category file where a review will look for it), or `declined (<who, why>)`.

Once a day the agent also adds a candidate for a whole class of findings (a category with at least 10 labelled
findings): a check, a standard or a suppression, with the counts. Set its `Status:` line to `accepted` and leave the
entry in the file: the agent reads the status to date the acceptance and to avoid proposing the class again. A check
that no check can hold is declined as `declined (<who>, no check can hold it)`, and the agent then proposes a standard.

    ## candidate: check for the <class> class (<date>, <ledger sid>)
    Status: candidate
    Class: <class>
    Kind: check | standard | suppression
    Counts: <labelled findings, how many fixed or accepted, how many rejected or ignored>
    Proposal: <what to add and where>

    ## candidate: finding <finding id> on <review> overruled (<date>, <ledger sid>)
    Status: candidate
    Finding: <review> <finding id>, <severity>: <the finding's text>
    Overruled by: <who>: <what they said>
    **How to apply:** none yet. A person accepts or declines it; until then no review checks against it.

## For review
