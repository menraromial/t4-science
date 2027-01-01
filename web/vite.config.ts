import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../src/t4science/web_dist",
    emptyOutDir: true,
    // la politique de sécurité refuse les polices en data:
    assetsInlineLimit: 0,
    chunkSizeWarningLimit: 1200,
  },
});
