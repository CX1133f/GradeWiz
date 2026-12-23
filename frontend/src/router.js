import { createRouter, createWebHashHistory } from 'vue-router'
import { LayoutDashboard, BookOpen, FileCheck, ScanText, ListChecks, Users, ChartNoAxesCombined, Settings } from 'lucide-vue-next'

const pages = {
  '/dashboard': () => import('./pages/DashboardPage.vue'),
  '/homework': () => import('./pages/HomeworkPage.vue'),
  '/exams': () => import('./pages/ExamsPage.vue'),
  '/smart': () => import('./pages/SmartPage.vue'),
  '/tasks': () => import('./pages/TasksPage.vue'),
  '/classes': () => import('./pages/ClassesPage.vue'),
  '/analytics': () => import('./pages/AnalyticsPage.vue'),
  '/settings': () => import('./pages/SettingsPage.vue'),
}

export const navGroups = [
  { label: '工作空间', items: [{ path: '/dashboard', name: '工作台', icon: LayoutDashboard }] },
  {
    label: '批改中心',
    items: [
      { path: '/homework', name: '作业批改', icon: BookOpen },
      { path: '/exams', name: '试卷批改', icon: FileCheck },
      { path: '/smart', name: '智能批阅', icon: ScanText },
      { path: '/tasks', name: '批阅任务', icon: ListChecks, badge: 'tasks' },
    ],
  },
  {
    label: '教学管理',
    items: [
      { path: '/classes', name: '班级管理', icon: Users },
      { path: '/analytics', name: '学情分析', icon: ChartNoAxesCombined },
    ],
  },
  { label: '系统', items: [{ path: '/settings', name: 'API 设置', icon: Settings }] },
]

const meta = {
  '/dashboard': { title: '工作台', desc: '教学与批阅总览' },
  '/homework': { title: '作业批改', desc: '创建作业、上传答卷，按整卷或切块方式评分' },
  '/exams': { title: '试卷批改', desc: '创建考试、切块配置，闭环管理整场成绩' },
  '/smart': { title: '智能批阅', desc: '无需参考答案：逐份提取题目并自行解题，只判对错与完整度' },
  '/tasks': { title: '批阅任务', desc: '批量上传答卷、启动批阅，实时查看三模型评分' },
  '/classes': { title: '班级管理', desc: '学生档案、每个学生的得分与知识点掌握' },
  '/analytics': { title: '学情分析', desc: '逐题平均分、知识点雷达与教学意见' },
  '/settings': { title: 'API 设置', desc: '三模型评分与 OCR 服务配置' },
}

const routes = [
  { path: '/', redirect: '/dashboard' },
  ...navGroups.flatMap(g => g.items).map(item => ({
    path: item.path,
    component: pages[item.path],
    meta: meta[item.path],
  })),
  { path: '/tasks/:id', component: () => import('./pages/TaskDetailPage.vue'), meta: { title: '批阅详情', desc: '原卷批阅痕迹 · 三模型评分 · 逐题复核', parents: [{ path: '/tasks', title: '批阅任务' }] } },
  { path: '/homework/:id', component: () => import('./pages/AssignmentDetailPage.vue'), meta: { title: '作业详情', kind: 'homework', parents: [{ path: '/homework', title: '作业批改' }] } },
  { path: '/exams/:id', component: () => import('./pages/AssignmentDetailPage.vue'), meta: { title: '考试详情', kind: 'exam', parents: [{ path: '/exams', title: '试卷批改' }] } },
  { path: '/smart/:id', component: () => import('./pages/AssignmentDetailPage.vue'), meta: { title: '智能批阅详情', kind: 'smart', parents: [{ path: '/smart', title: '智能批阅' }] } },
  { path: '/classes/:id', component: () => import('./pages/ClassDetailPage.vue'), meta: { title: '班级详情', parents: [{ path: '/classes', title: '班级管理' }] } },
  { path: '/classes/:id/students/:sid', component: () => import('./pages/StudentProfilePage.vue'), meta: { title: '学生画像', parents: [{ path: '/classes', title: '班级管理' }, { path: '/classes/:id', title: '班级详情' }] } },
  { path: '/assignments', redirect: '/homework' },
  { path: '/grading', redirect: '/tasks' },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
]

export default createRouter({ history: createWebHashHistory(), routes })