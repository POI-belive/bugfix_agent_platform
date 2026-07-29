import { config } from '@vue/test-utils'

// 测试环境不依赖 Element Plus 的过渡动画，避免异步动画干扰组件断言。
config.global.stubs = {
  transition: false,
  'transition-group': false,
}
