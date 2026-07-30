<script setup lang="ts">
import {
  PhActivity,
  PhBug,
  PhGearSix,
  PhKey,
  PhListBullets,
  PhMoon,
  PhPlus,
  PhSun,
} from '@phosphor-icons/vue'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'

import { useModelConfigStore } from './stores/model-config'
import { usePreferenceStore } from './stores/preferences'

const route = useRoute()
const preferences = usePreferenceStore()
const modelConfigStore = useModelConfigStore()

const pageTitle = computed(() => String(route.meta.title ?? 'BugFix Control'))
const modelConfigured = computed(() => modelConfigStore.configured)
const modelStatusLabel = computed(() => {
  if (modelConfigStore.loading) return '读取模型配置'
  if (modelConfigStore.error) return '模型配置读取失败'
  return modelConfigured.value ? '模型已配置' : '模型未配置'
})
const modelStatusDetail = computed(() => {
  if (modelConfigStore.error) return modelConfigStore.error
  if (!modelConfigStore.config) return 'Model Gateway'
  return `${modelConfigStore.config.provider} / ${modelConfigStore.config.model}`
})

onMounted(() => {
  preferences.applyTheme()
  void modelConfigStore.load()
})

watch(
  () => route.fullPath,
  () => {
    void modelConfigStore.load()
  },
)
</script>

<template>
  <ElConfigProvider :locale="zhCn">
    <div class="app-shell">
      <aside class="app-sidebar">
        <RouterLink
          class="brand"
          to="/runs"
          aria-label="返回运行列表"
        >
          <span class="brand-mark"><PhBug
            :size="21"
            weight="fill"
          /></span>
          <span>
            <strong>BugFix</strong>
            <small>CONTROL</small>
          </span>
        </RouterLink>

        <nav
          class="primary-nav"
          aria-label="主导航"
        >
          <RouterLink to="/runs">
            <PhListBullets :size="19" />
            <span>运行记录</span>
          </RouterLink>
          <RouterLink to="/runs/new">
            <PhPlus :size="19" />
            <span>发起修复</span>
          </RouterLink>
          <RouterLink to="/health">
            <PhActivity :size="19" />
            <span>平台状态</span>
          </RouterLink>
          <RouterLink to="/settings/model">
            <PhGearSix :size="19" />
            <span>模型配置</span>
          </RouterLink>
        </nav>

        <RouterLink
          class="sidebar-note model-note"
          :class="modelConfigured ? 'is-configured' : 'is-missing'"
          to="/settings/model"
        >
          <span class="model-note-dot" />
          <PhKey :size="18" />
          <div>
            <span>{{ modelStatusLabel }}</span>
            <small>{{ modelStatusDetail }}</small>
          </div>
        </RouterLink>
      </aside>

      <main class="app-main">
        <header class="app-topbar">
          <div>
            <span class="eyebrow">AUTONOMOUS ENGINEERING</span>
            <h1>{{ pageTitle }}</h1>
          </div>
          <button
            class="icon-button"
            type="button"
            :aria-label="preferences.theme === 'dark' ? '切换浅色主题' : '切换深色主题'"
            @click="preferences.toggleTheme"
          >
            <PhSun
              v-if="preferences.theme === 'dark'"
              :size="19"
            />
            <PhMoon
              v-else
              :size="19"
            />
          </button>
        </header>

        <RouterView />
      </main>
    </div>
  </ElConfigProvider>
</template>
