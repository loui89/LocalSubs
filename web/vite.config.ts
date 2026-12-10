import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// npm run dev proxies /api and /fuentes to the local Python server.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    outDir: '../localsubs/server/static',
    emptyOutDir: true,
    chunkSizeWarningLimit: 2000,
  },
  optimizeDeps: { exclude: ['jassub'] },
  worker: { format: 'es' },
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8760',
      '/fuentes': 'http://127.0.0.1:8760',
    },
  },
})
