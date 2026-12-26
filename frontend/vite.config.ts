import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Le bundle est construit localement dans findme/webui/ pour être servi par le
// serveur HTTP Python sans Node à l'exécution (aucun CDN, CSP default-src 'self').
export default defineConfig({
  plugins: [react()],
  base: '/',
  build: {
    outDir: '../findme/webui',
    emptyOutDir: true,
    assetsDir: 'assets',
    sourcemap: false,
  },
});
