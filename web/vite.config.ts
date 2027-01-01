import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../src/t4science/web_dist",
    emptyOutDir: true,
    // the security policy refuses data: fonts
    assetsInlineLimit: 0,
    chunkSizeWarningLimit: 1200,
  },
});
