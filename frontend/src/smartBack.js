import { useRouter } from 'vue-router'

// 返回语义统一：优先回到真正来处（保留其筛选/页签上下文）；
// 直接输 URL 进来（无站内历史）时退回固定列表页
export function useSmartBack(fallback) {
  const router = useRouter()
  return () => {
    const back = window.history.state?.back
    if (typeof back === 'string' && back && back !== router.currentRoute.value.fullPath) {
      router.back()
    } else {
      router.push(typeof fallback === 'function' ? fallback() : fallback)
    }
  }
}
