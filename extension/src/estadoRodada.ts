import type { Progresso } from "./tipos"

interface Armazenamento {
  get(chave: string): Promise<Record<string, unknown>>
  set(v: Record<string, unknown>): Promise<void>
}

/** Se o worker foi encerrado no meio de uma rodada, o "rodando" guardado fica velho: limpa. */
export async function limparRodadaObsoleta(area: Armazenamento, emAndamento: boolean): Promise<void> {
  if (emAndamento) return
  const rodada = (await area.get("rodada")).rodada as { rodando?: boolean; progresso?: Progresso | null } | undefined
  if (!rodada?.rodando) return
  await area.set({
    rodada: {
      progresso: rodada.progresso ?? null,
      rodando: false,
      fim: {
        motivo: "api",
        feitos: rodada.progresso?.feitos ?? 0,
        total: rodada.progresso?.total ?? 0,
        mensagem: "A rodada anterior foi interrompida. Clique em ▶ para recomeçar.",
      },
    },
  })
}
