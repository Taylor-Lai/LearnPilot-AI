<template>
  <main class="guide">
    <header>
      <Compass :size="29" />
      <h1>使用指南</h1>
      <p>选择你要做的事，直接进入对应的学习工具。</p>
    </header>
    <div class="guide-list">
      <article v-for="item in entries" :key="item.name">
        <component :is="item.icon" :size="25" />
        <div>
          <h2>{{ item.title }}</h2>
          <p>{{ item.help }}</p>
          <RouterLink :to="{ name: item.name }">{{ item.action }}</RouterLink>
        </div>
      </article>
    </div>
  </main>
</template>
<script setup>
import {
  BookOpenText,
  ChartNoAxesCombined,
  Compass,
  FlaskConical,
  MessagesSquare,
  NotebookPen,
  Route,
  SlidersHorizontal,
} from 'lucide-vue-next'
const entries = [
  {
    name: 'creator',
    title: '开设自己的课程',
    help: '上传讲义，按章节编写正文、知识点和练习。预览后发布，学生即可通过课程链接学习。版本记录里可以查看和恢复之前的内容。',
    action: '进入创作中心',
    icon: NotebookPen,
  },
  {
    name: 'courseCatalog',
    title: '选择一门课程开始学习',
    help: '打开课程目录查看各章的目标和先修知识。阅读中可以切换为知识卡，先回忆定义，再翻开要点。',
    action: '打开课程目录',
    icon: BookOpenText,
  },
  {
    name: 'profileBuilder',
    title: '让路径适合自己的基础',
    help: '在问卷里描述当前水平、时间和目标。登录后，画像和后续练习会关联到你的账户。',
    action: '建立学习画像',
    icon: SlidersHorizontal,
  },
  {
    name: 'learningPath',
    title: '继续上次的学习',
    help: '打开已保存的路径，找到未完成节点。完成该知识点的学习后更新进度。',
    action: '查看学习路径',
    icon: Route,
  },
  {
    name: 'aiTutor',
    title: '读到不明白的地方',
    help: '从章节中的知识点进入课程导师，提出具体疑问。回答带有证据时可查看摘录和来源。',
    action: '向课程导师提问',
    icon: MessagesSquare,
  },
  {
    name: 'multiAgentResource',
    title: '制作练习材料',
    help: '描述主题，选择讲义、练习、代码或微课等格式。任务完成后可以返回查看或导出材料。',
    action: '进入生成工作室',
    icon: FlaskConical,
  },
  {
    name: 'evaluation',
    title: '检查哪些知识还要练',
    help: '为一条学习路径开始测评，提交后查看掌握度和错题，再选择是否应用路径调整建议。',
    action: '开始技能测评',
    icon: ChartNoAxesCombined,
  },
]
</script>
<style scoped>
.guide {
  max-width: 1180px;
  margin: auto;
  padding: clamp(22px, 3.6vw, 48px);
}
header > svg {
  color: var(--accent-primary);
}
h1 {
  font-size: clamp(2rem, 3vw, 2.8rem);
  margin: 8px 0;
}
header p,
.guide-list p {
  color: var(--text-secondary);
}
.guide-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  margin-top: 25px;
}
article {
  display: flex;
  gap: 16px;
  align-items: flex-start;
  padding: clamp(15px, 2vw, 26px);
  background: #fff;
  border: 1px solid var(--border-default);
  border-radius: 12px;
}
article > svg {
  color: var(--accent-primary);
  flex: none;
}
h2 {
  font-size: 1.1rem;
  margin: 0;
}
article p {
  font-size: 0.92rem;
  line-height: 1.8;
}
article a {
  color: var(--accent-primary);
  font-weight: 650;
  font-size: 0.88rem;
  text-underline-offset: 4px;
}
@media (max-width: 760px) {
  .guide-list {
    grid-template-columns: 1fr;
  }
}
</style>
