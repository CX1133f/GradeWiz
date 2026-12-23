<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { BookOpen, ScanText, FileCheck, Users, Plus, ArrowRight, Inbox, CircleCheck, ListChecks, TriangleAlert, GraduationCap } from 'lucide-vue-next'
import StatCard from '../components/StatCard.vue'
import EmptyState from '../components/EmptyState.vue'
import {
  teacherName, pageLoading, dashboard, homeworkList, exams,
} from '../stores/app'

const router = useRouter()
const recent = computed(() => homeworkList.value.slice(0, 5))
const weakPoints = computed(() => dashboard.value.weak_points || [])
</script>

<template>
  <template v-if="pageLoading">
    <div class="grid-4 mb-5"><div v-for="i in 4" :key="i" class="skeleton card"></div></div>
    <div class="grid-2">
      <section class="panel"><div class="skeleton line"></div><div class="skeleton line short"></div><div class="skeleton line"></div></section>
      <section class="panel"><div class="skeleton line"></div><div class="skeleton line short"></div><div class="skeleton line"></div></section>
    </div>
  </template>
  <template v-else>
    <div class="page-head hero">
      <div class="page-head-main">
        <h1 class="page-title">欢迎回来，{{ teacherName }}</h1>
        <p class="page-desc">三种批阅方式 · 三模型共识评分 · 逐题知识点分析与教学意见</p>
      </div>
      <div class="page-head-actions">
        <el-button @click="router.push('/smart')"><ScanText :size="15"/> 智能批阅</el-button>
        <el-button type="primary" @click="router.push('/homework')"><Plus :size="15"/> 创建作业</el-button>
      </div>
    </div>

    <div class="quick-grid">
      <button type="button" class="quick-btn" @click="router.push('/homework')">
        <span class="quick-icon"><BookOpen :size="17"/></span>
        <span class="quick-text"><b>作业批改</b><small>整卷 / 切块评分</small></span>
      </button>
      <button type="button" class="quick-btn" @click="router.push('/exams')">
        <span class="quick-icon"><FileCheck :size="17"/></span>
        <span class="quick-text"><b>试卷批改</b><small>{{ exams.length }} 场考试</small></span>
      </button>
      <button type="button" class="quick-btn" @click="router.push('/smart')">
        <span class="quick-icon"><ScanText :size="17"/></span>
        <span class="quick-text"><b>智能批阅</b><small>无需答案，只判对错</small></span>
      </button>
      <button type="button" class="quick-btn" :class="{ alert: dashboard.awaiting_review > 0 }" @click="router.push('/tasks?status=pending')">
        <span class="quick-icon"><ListChecks :size="17"/></span>
        <span class="quick-text"><b>批阅任务</b><small>{{ dashboard.awaiting_review || 0 }} 份待复核</small></span>
      </button>
    </div>

    <div class="grid-4 mb-5">
      <StatCard label="我的班级" :value="dashboard.classes ?? 0" foot="个班级" :icon="Users" tone="indigo" to="/classes"/>
      <StatCard label="学生档案" :value="dashboard.students ?? 0" foot="名学生" :icon="GraduationCap" tone="teal" to="/classes"/>
      <StatCard label="待批阅" :value="dashboard.pending_tasks ?? 0" foot="份答卷" :icon="Inbox" tone="amber" to="/tasks?status=queued"/>
      <StatCard label="已确认成绩" :value="dashboard.completed_tasks ?? 0" foot="份已生效" :icon="CircleCheck" tone="green" to="/tasks?status=confirmed"/>
    </div>

    <div class="grid-2 wide">
      <section class="panel stretch-col">
        <div class="panel-head">
          <div><h3>最近作业</h3><p>创建作业、上传答卷并启动批阅</p></div>
          <button class="link-btn" type="button" @click="router.push('/homework')">查看全部 <ArrowRight :size="13"/></button>
        </div>
        <EmptyState v-if="!recent.length" :icon="Inbox" title="还没有作业" text="创建第一份作业后，就可以上传答卷并启动 AI 批阅。">
          <el-button size="small" type="primary" plain @click="router.push('/homework')">去创建作业</el-button>
        </EmptyState>
        <div v-for="a in recent" :key="a.id" class="list-row">
          <div class="row-icon"><BookOpen/></div>
          <div class="row-main">
            <b>{{ a.title }}</b>
            <small>{{ a.subject }} · {{ a.grading_mode === 'region' ? '切块批改' : a.grading_mode === 'smart' ? '智能批阅' : '整卷批改' }} · {{ a.file_count }} 份答卷</small>
          </div>
          <span class="chip" :class="a.confirmed_count >= a.task_count && a.task_count ? 'ok' : 'info'">{{ a.confirmed_count }} / {{ a.task_count }} 已确认</span>
          <el-button size="small" round plain type="primary" @click="router.push(`/tasks?assignment=${a.id}`)">去批阅</el-button>
        </div>
        <div v-if="homeworkList.length" class="panel-foot">
          共 {{ homeworkList.length }} 份作业 · {{ homeworkList.reduce((n, a) => n + (a.confirmed_count || 0), 0) }} 份答卷已确认
        </div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <div><h3>需要关注</h3><p>异常题与薄弱知识点</p></div>
          <button class="link-btn" type="button" @click="router.push('/analytics')">学情分析 <ArrowRight :size="13"/></button>
        </div>
        <div class="metrics mb-4">
          <div class="metric"><span>待复核</span><strong>{{ dashboard.awaiting_review ?? 0 }}<small>份</small></strong></div>
          <div class="metric"><span>异常卷</span><strong>{{ dashboard.anomaly_tasks ?? 0 }}<small>份</small></strong></div>
          <div class="metric"><span>平均掌握率</span><strong>{{ dashboard.mastery == null ? '—' : dashboard.mastery + '%' }}</strong></div>
        </div>
        <div v-if="dashboard.anomaly_tasks" class="hint-box danger mb-3">
          <TriangleAlert :size="14" style="vertical-align:-2px"/> 有 {{ dashboard.anomaly_tasks }} 份答卷存在三模型未达成共识的题目，需人工评分后才能确认。
          <el-button link type="danger" @click="router.push('/tasks?status=anomaly')">立即处理</el-button>
        </div>
        <template v-if="weakPoints.length">
          <div class="section-label">薄弱知识点</div>
          <div v-for="p in weakPoints" :key="p.name" class="list-row">
            <div class="row-main"><b>{{ p.name }}</b><small>{{ p.students }} 名学生 · {{ p.questions }} 道题</small></div>
            <span class="chip danger">{{ p.rate }}%</span>
          </div>
        </template>
        <EmptyState v-else :icon="CircleCheck" title="暂无薄弱知识点" text="完成批阅后，这里会列出掌握率偏低的知识点。"/>
      </section>
    </div>
  </template>
</template>