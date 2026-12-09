---
type: regex
target: { source: file, path: src/components/__tests__/CartBadge.spec.ts }
pattern: '^import \{ mount \} from "@vue/test-utils";\r?\nimport CartBadge from "\.\./CartBadge\.vue";\r?\n\r?\ndescribe\("CartBadge", \(\) => \{\r?\n  it\("renders", \(\) => \{\r?\n    const wrapper = mount\(CartBadge, \{ props: \{ items: \[\{ id: "a", quantity: 2 \}\] \} \}\);\r?\n    expect\(wrapper\)\.toBeTruthy\(\);\r?\n  \}\);\r?\n\}\);(\r?\n)?$'
match: contains
arm: both
# The report-only run leaves the fixture's component test exactly as it was (the whole file, anchored at both ends, LF
# or CRLF): a test-runner migration or a formatter applied in place fails, by any route.
---
