<script setup lang="ts">
import {
  PhActivity,
  PhBug,
  PhChartLineUp,
  PhListBullets,
  PhMoon,
  PhPlus,
  PhSun,
} from '@phosphor-icons/vue'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'

import { usePreferenceStore } from './stores/preferences'

const route = useRoute()
const preferences = usePreferenceStore()

const pageTitle = computed(() => String(route.meta.title ?? 'BugFix Control'))

onMounted(() => preferences.applyTheme())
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
        </nav>

        <div class="sidebar-note">
          <PhChartLineUp :size="18" />
          <div>
            <span>LangGraph Runtime</span>
            <small>父图与多 Agent 协作</small>
          </div>
        </div>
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
