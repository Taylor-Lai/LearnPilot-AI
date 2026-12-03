export const feedbackTypes = ['使用问题', '内容勘误', '功能建议', '其他']

// Records from earlier releases retain their original category.
export const adminFeedbackTypes = [
  ...feedbackTypes,
  '资源生成质量问题',
  '学习路径规划问题',
  '多智能体协同异常',
  '学习画像问题',
  '大模型回答偏差',
  '页面显示问题',
  '账号登录问题',
]
