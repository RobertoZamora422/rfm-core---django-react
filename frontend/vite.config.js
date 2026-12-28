import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { cloudflare } from '@cloudflare/vite-plugin'

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  plugins: [react(), ...(["test","ensayo"].includes(mode) ? [] : [cloudflare()])],
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.js',
  },
}))
