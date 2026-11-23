import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    // Same-origin in dev: the refresh cookie (path /api/v1/auth/) and csrftoken stay first-party.
    proxy: {
      '/api': { target: 'http://localhost:8000' },
    },
  },
});
