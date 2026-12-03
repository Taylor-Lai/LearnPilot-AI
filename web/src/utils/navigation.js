import {
  BookMarked,
  BookOpenText,
  ChartNoAxesCombined,
  Compass,
  FlaskConical,
  GraduationCap,
  LayoutDashboard,
  LibraryBig,
  MessagesSquare,
  NotebookPen,
  Route,
  SlidersHorizontal,
  UserRound,
} from 'lucide-vue-next'

export const workspaceLinks = [
  { name: 'home', title: '学习工作台', icon: LayoutDashboard },
  { name: 'courseCatalog', title: '课程中心', icon: BookOpenText },
  { name: 'learningPath', title: '学习路径', icon: Route },
  { name: 'evaluation', title: '技能测评', icon: ChartNoAxesCombined },
  { name: 'profileBuilder', title: '学习画像', icon: SlidersHorizontal },
]
export const toolLinks = [
  { name: 'creator', title: '创作中心', icon: NotebookPen },
  { name: 'resources', title: '资料库', icon: LibraryBig },
  { name: 'aiTutor', title: '课程导师', icon: MessagesSquare },
  { name: 'multiAgentResource', title: '生成工作室', icon: FlaskConical },
]
export const auxiliaryLinks = [
  { name: 'profile', title: '个人档案', icon: UserRound },
  { name: 'guide', title: '使用指南', icon: Compass },
  { name: 'feedback', title: '问题反馈', icon: BookMarked },
  { name: 'adminDashboard', title: '教学管理', icon: GraduationCap },
]
