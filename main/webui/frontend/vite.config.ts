import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'node:path'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const isPages = mode === 'pages'
  return {
    plugins: [react()],
    base: isPages
      ? (process.env.VITE_BASE_PATH || '/Local-AI-short-videos-generation/')
      : '/',
    build: {
      outDir: isPages
        ? path.resolve(__dirname, 'dist-pages')
        : path.resolve(__dirname, '../static'),
      emptyOutDir: true,
    },
    server: {
      port: 5173,
      proxy: {
        '/api': {
          target: 'http://127.0.0.1:8190',
          changeOrigin: true,
        },
        '/media': {
          target: 'http://127.0.0.1:8190',
          changeOrigin: true,
        },
        '/ws': {
          target: 'ws://127.0.0.1:8190',
          ws: true,
        },
      },
    },
  }
})
