import { defineConfig } from 'vite';

export default defineConfig({
  base: '/app/',
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', ws: true },
      '/health': 'http://127.0.0.1:8000',
      '/console': 'http://127.0.0.1:8000',
    },
  },
});
