import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The built files go to ../web, which mcp_server.py serves:
//   /          -> web/index.html
//   /static/*  -> web/*
export default defineConfig({
  plugins: [react()],
  base: '/static/',
  build: {
    outDir: '../web',
    emptyOutDir: false,
    assetsDir: 'assets',
    target: 'es2020',
    sourcemap: false,
  },
});
