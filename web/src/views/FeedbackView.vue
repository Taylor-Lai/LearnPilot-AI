<template>
  <main class="feedback">
    <header>
      <h1>问题反馈</h1>
      <p>描述你遇到的问题，或告诉我们哪个学习步骤可以改进。</p>
    </header>
    <form @submit.prevent="submit">
      <label>
        反馈类型
        <select v-model="form.type">
          <option v-for="type in feedbackTypes" :key="type">{{ type }}</option>
        </select>
      </label>
      <label>
        反馈内容
        <textarea
          v-model.trim="form.content"
          minlength="5"
          maxlength="5000"
          rows="6"
          required
          placeholder="在哪个页面？你希望发生什么，实际看到了什么？"
        ></textarea>
      </label>
      <label class="check">
        <input v-model="form.allowContact" type="checkbox" />
        我愿意收到关于这条反馈的回复
      </label>
      <label v-if="form.allowContact">
        邮箱或手机号
        <input v-model.trim="form.contact" required minlength="3" maxlength="255" />
      </label>
      <p v-if="message" role="status" :class="{ error: failed }">{{ message }}</p>
      <button class="ui-btn-primary" :disabled="busy">{{ busy ? '提交中…' : '提交反馈' }}</button>
    </form>
  </main>
</template>
<script setup>
import { reactive, ref } from 'vue'
import { submitFeedback } from '../api/feedback'
import { feedbackTypes } from '../utils/feedbackTypes'
const form = reactive({ type: feedbackTypes[0], content: '', contact: '', allowContact: false })
const busy = ref(false),
  failed = ref(false),
  message = ref('')
async function submit() {
  if (busy.value) return
  busy.value = true
  message.value = ''
  failed.value = false
  try {
    const result = await submitFeedback({ ...form, contact: form.allowContact ? form.contact : '' })
    message.value = '已收到反馈' + (result?.feedback?.id ? '，编号 ' + result.feedback.id : '') + '。'
    form.content = ''
  } catch (err) {
    failed.value = true
    message.value = err.message || '反馈提交失败，请重试。'
  } finally {
    busy.value = false
  }
}
</script>
<style scoped>
.feedback {
  padding: clamp(22px, 4vw, 52px);
  margin: auto;
  max-width: 850px;
}
h1 {
  font-size: 2.3rem;
  margin: 0;
}
header p {
  color: var(--text-secondary);
}
form {
  display: grid;
  gap: 19px;
  margin-top: 24px;
  padding: clamp(18px, 3vw, 34px);
  border: 1px solid var(--border-default);
  border-radius: 14px;
  background: #fff;
}
label {
  display: grid;
  gap: 7px;
  font-weight: 650;
  font-size: 0.92rem;
}
input,
select,
textarea {
  width: 100%;
  padding: 9px 12px;
  color: var(--text-primary);
  border: 1px solid var(--border-strong);
  border-radius: 8px;
  background: #fcfdf9;
}
textarea {
  resize: vertical;
}
.check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 450;
}
.check input {
  width: auto;
}
button {
  justify-self: start;
}
form p {
  margin: 0;
  color: var(--accent-primary);
}
.error {
  color: var(--danger);
}
</style>
