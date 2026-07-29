<script setup lang="ts">
import { PhArrowClockwise, PhArrowRight, PhGitBranch, PhMagnifyingGlass, PhPlus } from '@phosphor-icons/vue'
import { onMounted } from 'vue'

import StatusBadge from '../../shared/components/StatusBadge.vue'
import { formatDateTime } from '../../shared/format'
import { useRunListStore } from '../../stores/run-list'

const store = useRunListStore()

onMounted(() => void store.load())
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
