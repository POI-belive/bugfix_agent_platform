<script setup lang="ts">
import { PhArrowClockwise, PhCheckCircle, PhHeartbeat, PhWarningCircle } from '@phosphor-icons/vue'
import { onMounted, ref } from 'vue'

import { readableError } from '../../shared/api/errors'
import { platformApi, type PlatformHealth } from '../../shared/api/platform'

const health = ref<PlatformHealth | null>(null)
const loading = ref(false)
const error = ref('')

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    health.value = await platformApi.getHealth()
  } catch (caught) {
    error.value = readableError(caught)
  } finally {
    loading.value = false
  }
}

onMounted(() => void load())
</script>

<template>
  <section class="page">
    <div class="page-heading">
      <div>
        <h2>运行依赖健康状态</h2>
        <p>前端只探测当前配置实际启用的 Hermes 与隔离测试服务。</p>
      </div>
      <ElButton
        :loading="loading"
        @click="load"
      >
        <PhArrowClockwise :size="17" />重新检测
      </ElButton>
    </div>

    <ElAlert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <div
      v-if="health"
      class="health-summary surface"
    >
      <component
        :is="health.status === 'healthy' ? PhCheckCircle : PhWarningCircle"
        :size="30"
        weight="fill"
      />
      <div>
        <strong>{{ health.status === 'healthy' ? '平台依赖正常' : '平台处于降级状态' }}</strong>
        <span>{{ health.status === 'healthy' ? '工作流具备完整执行条件' : '至少一个已启用组件无法访问' }}</span>
      </div>
    </div>

    <div class="health-grid">
      <div
        v-for="service in health?.services ?? []"
        :key="service.id"
        class="service-row surface"
      >
        <span
          class="service-icon"
          :class="`is-${service.status}`"
        ><PhHeartbeat :size="21" /></span>
        <div class="service-copy">
          <strong>{{ service.label }}</strong>
          <code>{{ service.id }}</code>
          <p>{{ service.message || (service.status === 'disabled' ? '当前运行模式未启用' : '健康检查已通过') }}</p>
        </div>
        <div class="service-status">
          <ElTag :type="service.status === 'healthy' ? 'success' : service.status === 'unhealthy' ? 'danger' : 'info'">
            {{ service.status === 'healthy' ? '正常' : service.status === 'unhealthy' ? '异常' : '未启用' }}
          </ElTag>
          <small v-if="service.latency_ms !== null && service.latency_ms !== undefined">{{ service.latency_ms }} ms</small>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.health-summary {
  display: flex;
  align-items: center;
  gap: 13px;
  margin-bottom: 16px;
  padding: 18px;
  color: var(--success);
}

.health-summary strong,
.health-summary span {
  display: block;
}

.health-summary span {
  margin-top: 4px;
  color: var(--text-secondary);
}

.health-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(260px, 1fr));
  gap: 14px;
}

.service-row {
  display: grid;
  grid-template-columns: 42px 1fr auto;
  gap: 12px;
  padding: 17px;
}

.service-icon {
  display: grid;
  width: 38px;
  height: 38px;
  place-items: center;
  border-radius: 8px;
  background: var(--bg-subtle);
  color: var(--text-muted);
}

.service-icon.is-healthy {
  background: var(--success-soft);
  color: var(--success);
}

.service-icon.is-unhealthy {
  background: var(--danger-soft);
  color: var(--danger);
}

.service-copy strong,
.service-copy code {
  display: block;
}

.service-copy code {
  margin-top: 3px;
  color: var(--text-muted);
  font-size: 10px;
}

.service-copy p {
  margin: 10px 0 0;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.5;
}

.service-status {
  display: grid;
  align-content: start;
  justify-items: end;
  gap: 6px;
}

.service-status small {
  color: var(--text-muted);
  font: 10px var(--font-mono);
}
</style>
