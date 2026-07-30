<script setup lang="ts">
import {
  PhArrowClockwise,
  PhArrowRight,
  PhCheckCircle,
  PhGitBranch,
  PhKey,
  PhMagnifyingGlass,
  PhPlus,
  PhWarningCircle,
} from '@phosphor-icons/vue'
import { computed, onMounted } from 'vue'

import StatusBadge from '../../shared/components/StatusBadge.vue'
import { formatDateTime } from '../../shared/format'
import { useModelConfigStore } from '../../stores/model-config'
import { useRunListStore } from '../../stores/run-list'

const store = useRunListStore()
const modelConfigStore = useModelConfigStore()

const modelStatus = computed(() =>
  modelConfigStore.configured ? 'configured' : 'missing',
)

onMounted(() => {
  void store.load()
  void modelConfigStore.load()
})
</script>

<template>
  <section class="page">
    <div class="page-heading">
      <div>
        <h2>自动修复运行</h2>
        <p>查看每次 Bug 修复的当前节点、迭代轮次和人工审批状态。</p>
      </div>
      <ElButton
        type="primary"
        tag="router-link"
        to="/runs/new"
      >
        <PhPlus :size="17" />
        发起修复
      </ElButton>
    </div>

    <div
      class="model-status surface"
      :class="`is-${modelStatus}`"
    >
      <span class="model-status-icon">
        <component
          :is="modelStatus === 'configured' ? PhCheckCircle : PhWarningCircle"
          :size="24"
          weight="fill"
        />
      </span>
      <div class="model-status-copy">
        <strong>{{ modelStatus === 'configured' ? '模型 API Key 已配置' : '模型 API Key 未配置' }}</strong>
        <span v-if="modelConfigStore.error">{{ modelConfigStore.error }}</span>
        <span v-else-if="modelConfigStore.config">
          {{ modelConfigStore.config.provider }} / {{ modelConfigStore.config.model }}
          <template v-if="modelConfigStore.config.api_key_hint"> · {{ modelConfigStore.config.api_key_hint }}</template>
        </span>
        <span v-else>{{ modelConfigStore.loading ? '正在读取模型网关配置' : '尚未读取模型网关配置' }}</span>
      </div>
      <ElButton
        text
        tag="router-link"
        to="/settings/model"
      >
        <PhKey :size="17" />
        模型配置
      </ElButton>
      <ElButton
        text
        :loading="modelConfigStore.loading"
        @click="modelConfigStore.load"
      >
        <PhArrowClockwise :size="17" />
      </ElButton>
    </div>

    <div class="surface">
      <div class="run-toolbar">
        <ElInput
          v-model="store.query"
          clearable
          placeholder="搜索 Bug、项目或 Thread ID"
        >
          <template #prefix>
            <PhMagnifyingGlass :size="17" />
          </template>
        </ElInput>
        <ElSelect
          v-model="store.statusFilter"
          placeholder="全部状态"
          clearable
        >
          <ElOption
            label="运行中"
            value="busy"
          />
          <ElOption
            label="等待人工"
            value="interrupted"
          />
          <ElOption
            label="空闲"
            value="idle"
          />
          <ElOption
            label="错误"
            value="error"
          />
        </ElSelect>
        <ElButton
          :loading="store.loading"
          @click="store.load"
        >
          <PhArrowClockwise :size="17" />
          刷新
        </ElButton>
      </div>

      <ElAlert
        v-if="store.error"
        :title="store.error"
        type="error"
        show-icon
        :closable="false"
      />

      <ElTable
        v-loading="store.loading"
        :data="store.filteredItems"
        stripe
      >
        <ElTableColumn
          label="Bug / 项目"
          min-width="340"
        >
          <template #default="{ row }">
            <RouterLink
              class="run-title"
              :to="`/runs/${row.threadId}`"
            >
              <strong>{{ row.title }}</strong>
              <span><PhGitBranch :size="14" /> {{ row.project }}</span>
            </RouterLink>
          </template>
        </ElTableColumn>
        <ElTableColumn
          label="状态"
          width="130"
        >
          <template #default="{ row }">
            <StatusBadge
              :status="row.status"
              :final-status="row.finalStatus"
            />
          </template>
        </ElTableColumn>
        <ElTableColumn
          label="修复轮次"
          width="110"
        >
          <template #default="{ row }">
            第 {{ row.iteration || 0 }} 轮
          </template>
        </ElTableColumn>
        <ElTableColumn
          label="更新时间"
          width="180"
        >
          <template #default="{ row }">
            {{ formatDateTime(row.updatedAt) }}
          </template>
        </ElTableColumn>
        <ElTableColumn
          label=""
          width="70"
          align="right"
        >
          <template #default="{ row }">
            <ElButton
              circle
              text
              tag="router-link"
              :to="`/runs/${row.threadId}`"
              aria-label="查看运行"
            >
              <PhArrowRight :size="17" />
            </ElButton>
          </template>
        </ElTableColumn>
        <template #empty>
          <div class="empty-state">
            <div>
              <PhGitBranch :size="34" />
              <div>暂无运行记录</div>
              <small>发起第一个 Bug 修复后会在这里看到实时状态。</small>
            </div>
          </div>
        </template>
      </ElTable>
    </div>
  </section>
</template>

<style scoped>
.run-toolbar {
  display: grid;
  grid-template-columns: minmax(280px, 460px) 150px auto;
  gap: 10px;
  padding: 14px;
  border-bottom: 1px solid var(--border);
}

.run-toolbar .el-alert {
  grid-column: 1 / -1;
}

.surface > .el-alert {
  margin: 12px;
}

.model-status {
  display: grid;
  grid-template-columns: 38px 1fr auto auto;
  gap: 12px;
  align-items: center;
  margin-bottom: 16px;
  padding: 14px 16px;
}

.model-status-icon {
  display: grid;
  width: 34px;
  height: 34px;
  place-items: center;
  border-radius: 8px;
}

.model-status.is-configured .model-status-icon {
  background: var(--success-soft);
  color: var(--success);
}

.model-status.is-missing .model-status-icon {
  background: var(--warning-soft);
  color: var(--warning);
}

.model-status-copy strong,
.model-status-copy span {
  display: block;
}

.model-status-copy span {
  margin-top: 3px;
  color: var(--text-secondary);
  font-size: 12px;
}

.run-title {
  display: inline-grid;
  gap: 5px;
}

.run-title strong {
  font-size: 14px;
}

.run-title span {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--text-muted);
  font-size: 12px;
}

.run-title:hover strong {
  color: var(--accent);
}

.empty-state small {
  display: block;
  margin-top: 7px;
}
</style>
