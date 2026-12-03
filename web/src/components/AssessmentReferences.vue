<template>
  <section class="references">
    <h3>{{ title }}</h3>
    <details v-for="item in items" :key="item.attempt_id ?? item.question_id">
      <summary>{{ item.stem }}</summary>
      <p>
        <strong>你的回答</strong>
        {{ item.user_answer }}
      </p>
      <p>
        <strong>参考要点</strong>
        {{ item.correct_answer }}
      </p>
      <p v-if="item.explanation">{{ item.explanation }}</p>
    </details>
  </section>
</template>

<script setup>
defineProps({ title: { type: String, required: true }, items: { type: Array, required: true } })
</script>

<style scoped>
.references {
  margin-top: 1.5rem;
}
details {
  padding: 0.8rem 0;
  border-top: 1px solid var(--border-default);
}
summary {
  cursor: pointer;
  font-weight: 600;
}
p {
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}
</style>
