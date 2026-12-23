import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  base: "./", // le site fonctionne à la racine comme dans un sous-dossier
  build: { outDir: "../app/site", emptyOutDir: true, chunkSizeWarningLimit: 1500 },
});
