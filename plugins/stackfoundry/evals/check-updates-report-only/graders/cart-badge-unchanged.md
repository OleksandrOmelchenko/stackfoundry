---
type: regex
target: { source: file, path: src/components/CartBadge.vue }
pattern: '^<script setup lang="ts">\r?\nimport \{ computed \} from "vue";\r?\n\r?\ninterface CartItem \{\r?\n  id: string;\r?\n  quantity: number;\r?\n\}\r?\n\r?\nconst props = defineProps<\{ items: CartItem\[\] \}>\(\);\r?\n\r?\nconst count = computed\(\(\) => props\.items\.length\);\r?\n</script>\r?\n\r?\n<template>\r?\n  <span v-if="count > 0" class="cart-badge" aria-label="Items in cart">\{\{ count \}\}</span>\r?\n</template>(\r?\n)?$'
match: contains
arm: both
# The report-only run leaves the fixture's component exactly as it was (the whole file, anchored at both ends, LF or
# CRLF): a framework migration or a formatter applied in place fails, by any route.
---
