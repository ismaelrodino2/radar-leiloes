import { expect, it } from "vitest"
import { limparRodadaObsoleta } from "../src/estadoRodada"

function armazenamento(inicial: unknown) {
  const dados: Record<string, unknown> = inicial === undefined ? {} : { rodada: inicial }
  return {
    dados,
    get: async () => ({ ...dados }),
    set: async (v: Record<string, unknown>) => void Object.assign(dados, v),
  }
}

it("rodando:true sem rodada em andamento vira interrompida", async () => {
  const a = armazenamento({ rodando: true, progresso: { total: 5, feitos: 2, atual: "3" } })
  await limparRodadaObsoleta(a, false)
  expect(a.dados.rodada).toMatchObject({ rodando: false, fim: { motivo: "api", feitos: 2, total: 5 } })
})
it("não mexe se há rodada em andamento", async () => {
  const a = armazenamento({ rodando: true })
  await limparRodadaObsoleta(a, true)
  expect(a.dados.rodada).toEqual({ rodando: true })
})
it("não mexe se já terminou ou não existe", async () => {
  const a = armazenamento({ rodando: false })
  await limparRodadaObsoleta(a, false)
  expect(a.dados.rodada).toEqual({ rodando: false })
  const b = armazenamento(undefined)
  await limparRodadaObsoleta(b, false)
  expect(b.dados.rodada).toBeUndefined()
})
