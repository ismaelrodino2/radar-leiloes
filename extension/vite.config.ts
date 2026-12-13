import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { resolve } from "node:path"
import { defineConfig } from "vitest/config"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": resolve(import.meta.dirname, "src") } },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rollupOptions: {
      input: {
        popup: resolve(import.meta.dirname, "popup.html"),
        opcoes: resolve(import.meta.dirname, "opcoes.html"),
        radar: resolve(import.meta.dirname, "radar.html"),
        worker: resolve(import.meta.dirname, "src/worker.ts"),
      },
      output: {
        entryFileNames: (chunk) => (chunk.name === "worker" ? "worker.js" : "assets/[name]-[hash].js"),
      },
    },
  },
  test: {
    // Os testes de lógica rodam em Node; os de tela (.tsx), em jsdom com os matchers do Testing Library.
    projects: [
      { extends: true, test: { name: "node", include: ["tests/**/*.test.ts"], environment: "node" } },
      {
        extends: true,
        test: {
          name: "dom",
          include: ["tests/**/*.test.tsx"],
          environment: "jsdom",
          setupFiles: ["tests/radar/setup.ts"],
        },
      },
    ],
  },
})
