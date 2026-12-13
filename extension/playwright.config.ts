import { defineConfig } from "@playwright/test"

// Teste de fumaça da extensão já compilada (`dist/`), num navegador de verdade.
// Não visita a Caixa (o site manda navegador automático para uma página anti-robô).
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 30_000,
  reporter: "list",
})
