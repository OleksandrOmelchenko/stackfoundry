---
type: regex
target: { source: file, path: target-map.json }
pattern: app-model-aspnet-core
arm: with-only
# A literal stackfoundry pack id, named by neither the prompt nor the fixture: the baseline cannot know it.
# stacks-split grades the same split in plain words on both arms.
---
