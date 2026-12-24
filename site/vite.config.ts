import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The built files go to ../web, which mcp_server.py serves:
//   /          -> web/index.html
//   /static/*  -> web/*
// The build clears web/ first, so old bundles do not pile up.
// Static files (og.png) come from site/public/.
export default defineConfig({
  plugins: [react()],
  base: '/static/',
  build: {
    outDir: '../web',
    emptyOutDir: true,
    assetsDir: 'assets',
    target: 'es2020',
    sourcemap: false,
  },
});
