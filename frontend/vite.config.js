import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Vitest (npm test). Test files are never imported by the app, so `vite build` leaves them out.
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.js'],
    include: ['src/**/*.test.{js,jsx}'],
    css: false,
    restoreMocks: true,
  },
  server: {
    port: 5173,
    strictPort: true,
    // Same-origin in dev: the refresh cookie (path /api/v1/auth/) and csrftoken stay first-party.
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        // runserver down → answer 502 like Nginx does in production (Vite's default is an empty 500,
        // which the app would show as a server bug rather than "temporarily unavailable").
        configure: (proxy) => {
          proxy.on('error', (_err, _req, res) => {
            if (res && 'writeHead' in res && !res.headersSent && !res.writableEnded) {
              res.writeHead(502, { 'Content-Type': 'text/plain' }).end('Bad Gateway');
            }
          });
        },
      },
    },
  },
});
