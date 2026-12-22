import { defineConfig } from 'vite';

export default defineConfig({
  // Relative URLs, so the build works at the domain root or inside a sub-folder.
  base: './',
  build: {
    // Three.js is one large library; the default 500 kB warning is just noise here.
    chunkSizeWarningLimit: 1000,
  },
});
