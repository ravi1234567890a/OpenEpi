import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  // The globe and chart libraries are large, but each loads only when first needed.
  build: { chunkSizeWarningLimit: 2500 },
})
