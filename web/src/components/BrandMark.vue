<template>
  <span class="brand-lockup">
    <span class="brand-symbol" aria-hidden="true"><Orbit :size="27" :stroke-width="1.65" /></span>
    <span>
      Learn
      <span class="brand-light">Pilot</span>
    </span>
  </span>
</template>
<script setup>
import { Orbit } from 'lucide-vue-next'
</script>
<style scoped>
.brand-lockup {
  display: inline-flex;
  gap: 10px;
  align-items: center;
  font: 750 1.45rem/1 var(--font-display);
  letter-spacing: -0.065em;
  color: var(--forest);
}
.brand-light {
  font-weight: 490;
}
.brand-symbol {
  width: 37px;
  height: 37px;
  display: grid;
  place-items: center;
  border-radius: 11px;
  background: var(--forest);
  color: #e9c97d;
}
</style>
