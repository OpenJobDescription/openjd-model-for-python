Fixes: *<insert link to GitHub issue here>*

### What was the problem/requirement? (What/Why)

### What was the solution? (How)

### What is the impact of this change?

### How was this change tested?

See [DEVELOPMENT.md](https://github.com/OpenJobDescription/openjd-model-for-python/blob/mainline/DEVELOPMENT.md#testing) for information on running tests.

- Have you run the unit tests?
- [ ] This change was made with the implement-change skill (`skills/implement-change/SKILL.md`)

### Audit findings and fixes

List what each `implement-change` audit round found and how you resolved each finding: fixed (how), accepted or deferred (why), withdrawn (the evidence), or left out of scope. Then say how the loop ended: on a clean round (name it, and say when it was the exploratory review after the three-round stop), at a round limit, after the one round of a docs-only change, on an `ENVIRONMENT FAILURE`, or by the user's decision, such as stopping at the three-round stop or at the design note for a repeated class of high. Name every fix that no round audited as unaudited: the last round's fixes when that round was not clean, the fixes from a docs-only change's round, and low findings fixed after a clean round. List any mutations or stress probes still untested when the loop ended (quality-criteria §6 "Mutation testing"). A tool's statistic, such as "0 mutations missed" or the coverage percentage, does not replace the verdict. If no audit applies, say which of the skill's exemptions covers this PR. An empty section means the audit loop did not run.

Keep the branch's per-stage commits (the implement commit, then a fix commit for each audit round that changed files) so reviewers can follow the loop. Don't squash them before opening the PR.

### Was this change documented?

- Are relevant docstrings in the code base updated?

### Is this a breaking change?

A breaking change is one that modifies a public contract in a way that is not backwards compatible. See the
[Public Interfaces](https://github.com/OpenJobDescription/openjd-model-for-python/blob/mainline/DEVELOPMENT.md#the-packages-public-interface) section
of the DEVELOPMENT.md for more information on the public contracts.

If so, then please describe the changes that users of this package must make to update their scripts, or Python applications.

### Does this change impact security?

- Does the change need to be threat modeled? For example, does it create or modify files/directories that must only be readable by the process owner?
    - If so, then please label this pull request with the "security" label. We'll work with you to analyze the threats.

----

*By submitting this pull request, I confirm that you can use, modify, copy, and redistribute this contribution, under the terms of your choice.*