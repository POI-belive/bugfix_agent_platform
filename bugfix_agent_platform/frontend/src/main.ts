import { createPinia } from 'pinia'
import { createApp } from 'vue'
import ElementPlus from 'element-plus'

import App from './App.vue'
import { router } from './app/router'
import 'element-plus/dist/index.css'
import './app/styles/tokens.css'
import './app/styles/base.css'
import './app/styles/element.css'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'

createApp(App).use(createPinia()).use(router).use(ElementPlus).mount('#app')
