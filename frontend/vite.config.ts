import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const apiProxyTarget =
  process.env.NEXUS_API_PROXY_TARGET ?? 'http://127.0.0.1:8001';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5174,
    strictPort: true,
    watch: {
      usePolling: process.env.NEXUS_WATCH_POLLING === 'true',
      interval: 500,
    },
    proxy: {
      '/api': {
        target: apiProxyTarget,
      },
    },
  },
});
