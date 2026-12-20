import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

export default defineConfig(({ mode }) => {
  // Load the shared .env from AI-Harness/ (two levels up from frontend/lvl2/)
  const env = loadEnv(mode, path.resolve(__dirname, '../..'), '')

  const port = parseInt(env.VITE_DEV_PORT ?? '5174', 10)
  const apiBase = env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8001'
  const started = new WeakMap<object, number>()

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
          configure: (proxy) => {
            proxy.on('proxyReq', (_proxyReq, req) => {
              started.set(req, Date.now())
              console.log(`[api] -> ${req.method} ${req.url} user=${req.headers['x-user-id'] || '-'}`)
            })
            proxy.on('proxyRes', (res, req) => {
              const ms = Date.now() - (started.get(req) ?? Date.now())
              console.log(`[api] <- ${req.method} ${req.url} ${res.statusCode} ${ms}ms`)
            })
            proxy.on('error', (err, req) => {
              console.log(`[api] !! ${req.method} ${req.url} ${err.message}`)
            })
          },
        },
      },
    },
  }
})
