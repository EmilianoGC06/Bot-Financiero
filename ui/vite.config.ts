import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { host: '127.0.0.1', port: 5180, strictPort: true, proxy: { '/v1': 'http://127.0.0.1:8080' } },
  preview: { host: '127.0.0.1', port: 5180, proxy: { '/v1': 'http://127.0.0.1:8080' } },
})
