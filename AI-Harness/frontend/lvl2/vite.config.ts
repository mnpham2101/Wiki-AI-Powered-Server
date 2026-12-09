import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

export default defineConfig(({ mode }) => {
  // Load the shared .env from AI-Harness/ (two levels up from frontend/lvl2/)
  const env = loadEnv(mode, path.resolve(__dirname, '../..'), '')

  const port = parseInt(env.VITE_DEV_PORT ?? '5174', 10)
  const apiBase = env.VITE_API_BASE_URL ?? 'http://localhost:8001'

  return {
    plugins: [react()],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, 'src'),
      },
    },
    server: {
      port,
      strictPort: true,
      proxy: {
        '/api': {
          target: apiBase,
          changeOrigin: true,
        },
      },
    },
  }
})
