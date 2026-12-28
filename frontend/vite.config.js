import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { cloudflare } from '@cloudflare/vite-plugin'

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  plugins: [react(), ...(["test","ensayo"].includes(mode) ? [] : [cloudflare()])],
  build: {
    rollupOptions: {
      input: {
        core: fileURLToPath(new URL('./index.html', import.meta.url)),
        operaciones: fileURLToPath(new URL('./operaciones/index.html', import.meta.url)),
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.js',
  },
}))
