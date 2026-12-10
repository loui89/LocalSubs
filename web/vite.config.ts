import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// La interfaz compilada la sirve el servidor local de Python (rotulo/server).
// En desarrollo (npm run dev) las llamadas a /api y /fuentes van a ese servidor.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    outDir: '../rotulo/server/static',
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
