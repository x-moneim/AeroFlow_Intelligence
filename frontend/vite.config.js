import { existsSync } from 'node:fs'
import { cwd } from 'node:process'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const { VITE_API_BASE_URL } = loadEnv(mode, cwd(), 'VITE_')
  const api = new URL(VITE_API_BASE_URL || 'http://localhost:8000')

  // The Compose URL points to the host's published port. Vite runs in the frontend container.
  const useComposeBackend = existsSync('/.dockerenv')
    && ['localhost', '127.0.0.1', '[::1]'].includes(api.hostname)
  const target = useComposeBackend ? 'http://backend:8000' : api.href

  return {
    plugins: [react()],
    server: {
      proxy: {
        '/api': {
          target,
          changeOrigin: true,
        },
        '/ws/live': {
          target,
          changeOrigin: true,
          ws: true,
        },
      },
    },
  }
})
