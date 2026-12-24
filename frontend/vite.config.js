import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5205,
    proxy: {
      '/auth': 'http://127.0.0.1:8105',
      '/ops': 'http://127.0.0.1:8105',
      '/workflows': 'http://127.0.0.1:8105',
      '/mocks': 'http://127.0.0.1:8105',
      '/healthz': 'http://127.0.0.1:8105',
    },
  },
})
