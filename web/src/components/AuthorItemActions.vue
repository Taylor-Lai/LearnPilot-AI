<script setup>
import { ArrowDown, ArrowUp, Trash2 } from 'lucide-vue-next'
defineProps({
  noun: { type: String, required: true },
  index: { type: Number, required: true },
  count: { type: Number, required: true },
})
defineEmits(['move', 'remove'])
</script>
<template>
  <div class="au-item-actions">
    <template v-if="count > 1">
      <button
        class="au-icon-btn"
        :disabled="index === 0"
        :aria-label="'上移' + noun + ' ' + (index + 1)"
        title="向上移动"
        @click="$emit('move', -1)"
      >
        <ArrowUp :size="15" />
      </button>
      <button
        class="au-icon-btn"
        :disabled="index === count - 1"
        :aria-label="'下移' + noun + ' ' + (index + 1)"
        title="向下移动"
        @click="$emit('move', 1)"
      >
        <ArrowDown :size="15" />
      </button>
    </template>
    <button
      class="au-icon-btn danger"
      :aria-label="'删除' + noun + ' ' + (index + 1)"
      :title="'删除' + noun"
      @click="$emit('remove')"
    >
      <Trash2 :size="15" />
    </button>
  </div>
</template>
