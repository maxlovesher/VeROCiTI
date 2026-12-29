import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Where the backend runs; VEROCITI_BACKEND_URL points a second dashboard at another one.
const backend = process.env.VEROCITI_BACKEND_URL || 'http://127.0.0.1:5000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    watch: {
      // Crash dumps and logs are written (and locked) by other tools; watching them made
      // the dev server die with EBUSY on Windows, taking the whole app down with it.
      ignored: ['**/*.stackdump', '**/*.log'],
    },
    proxy: {
      '/api': {
        target: backend,
        changeOrigin: true,
      },
      '/anpr': {
        target: backend,
        changeOrigin: true,
      },
      '/live': {
        target: backend,
        changeOrigin: true,
      },
      '/dossier': {
        target: backend,
        changeOrigin: true,
      },
    },
  },
})
