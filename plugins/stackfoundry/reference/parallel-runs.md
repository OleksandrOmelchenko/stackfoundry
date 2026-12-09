# Running agents and builds in parallel without breaking the tree

The one home of these rules: `quality-sweep`, `fix-loop` and every orchestrator that fans agents out over one
working tree link here. Every rule here cost a failed run once.

- **Read-only agents run in parallel**: hunters, specialists, verifiers, designers, and test reviewers once their
  skill's central gate has built.
- **At most 20 subagents at once.** Past the concurrent-subagent limit a spawn fails instead of queueing, so the
  tail of a wide one-message fan-out never runs. A wider fan-out goes in batches of at most 20 per message, the next
  batch sent as earlier agents return. The limit counts every agent running, across skills that run in parallel. A
  spawn that fails is listed under Not covered with what it would have checked, never dropped silently.
- **Builders run one at a time**: test writers, test fixers, the gate. Two builds in one tree fight over the same
  output folders.
- **Never rebuild while a no-build reviewer is running**: it would test half-new binaries. Edit, then wait.
- Whatever the target profile's gate preconditions say must be stopped (a running service that locks build output)
  is stopped before a build and restored at the end. Ask the user before stopping anything you did not start.
- Tell every sub-agent the concurrency rule that applies to it ("read-only, do not build: another agent is
  building").
- Never run two test runs at once that share external state (one database, one container, one browser profile):
  each resets what the other is using.
