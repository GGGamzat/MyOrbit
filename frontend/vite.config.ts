import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

// В Docker прокси смотрит на сервис backend, при локальном запуске — на localhost:8000
const proxyTarget = process.env.VITE_PROXY_TARGET ?? 'http://localhost:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    strictPort: true,
    proxy: { '/api': { target: proxyTarget, changeOrigin: true } },
    // На Windows + Docker файловые события из смонтированной папки не доходят до контейнера,
    // поэтому в Compose включается опрос (polling): без него HMR не срабатывает
    watch: process.env.VITE_USE_POLLING === 'true' ? { usePolling: true, interval: 300 } : undefined,
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
});