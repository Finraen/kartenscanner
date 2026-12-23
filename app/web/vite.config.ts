import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Gebaut nach app/static/dist; der Python-Server liefert es aus. Im Dev-Modus gehen /api und /img an den Testserver.
export default defineConfig({
  plugins: [react()],
  base: "/static/dist/",
  build: { outDir: "../static/dist", emptyOutDir: true },
  server: { port: 5173, proxy: { "/api": { target: "http://127.0.0.1:8766", changeOrigin: false }, "/img": "http://127.0.0.1:8766" } },
});
