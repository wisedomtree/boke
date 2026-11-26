import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: 5173,
    // 本地开发代理到 FastAPI 后端，规避 CORS 并在生产剥离
    // 后端端口可用 VITE_API_PORT 覆盖（如多实例/隔离实测时指向 8123），默认 8765
    proxy: {
      '/api': { target: `http://127.0.0.1:${process.env.VITE_API_PORT || 8765}`, changeOrigin: true },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    chunkSizeWarningLimit: 800,
    // 代码分割：把体积大的第三方（highlight.js/markdown-it/dompurify）拆成独立 chunk，
    // 并按路由懒加载，减少首屏与常驻内存占用
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/highlight.js')) return 'hljs'
          if (id.includes('node_modules/markdown-it') || id.includes('node_modules/dompurify')) return 'md'
          // 重依赖独立成块：星河(three)、编辑器(milkdown，Vditor 仅回退时动态加载)、平滑滚动(lenis)
          if (id.includes('node_modules/three')) return 'three'
          if (id.includes('node_modules/@milkdown') || id.includes('node_modules/prosemirror')) return 'milkdown'
          if (id.includes('node_modules/lenis')) return 'lenis'
          if (id.includes('node_modules/vue')) return 'vue'
          if (id.includes('node_modules/pinia')) return 'pinia'
        },
      },
    },
  },
})