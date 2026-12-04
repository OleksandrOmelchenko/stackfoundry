# Running agents and builds in parallel without breaking the tree

The one home of these rules: `quality-sweep`, `fix-loop` and every orchestrator that fans agents out over one
working tree link here. Every rule here cost a failed run once.

- **Read-only agents run in parallel**: hunters, specialists, verifiers, designers, and test reviewers once their
  skill's central gate has built.
- **Builders run one at a time**: test writers, test fixers, the gate. Two builds in one tree fight over the same
  output folders.
- **Never rebuild while a no-build reviewer is running**: it would test half-new binaries. Edit, then wait.
- Whatever the target profile's gate preconditions say must be stopped (a running service that locks build output)
  is stopped before a build and restored at the end. Ask the user before stopping anything you did not start.
- Tell every sub-agent the concurrency rule that applies to it ("read-only, do not build: another agent is
  building").
- Never run two test runs at once that share external state (one database, one container, one browser profile):
  each resets what the other is using.
