import type { ItemImovel, MotivoSemPonto } from "../api"
import type { CorPonto } from "./cores"

// Só combina o que o servidor mandou (passou_na_etapa1, red_flags, ponto): nenhuma regra de negócio.

export interface GrupoMapa {
  chave: string
  lat: number
  lon: number
  itens: ItemImovel[]
  cor: CorPonto
  /** Todos do grupo foram achados só pela rua: a posição é aproximada. */
  vazado: boolean
}

const FORCA: Record<CorPonto, number> = { cinza: 0, verde: 1, vermelho: 2 }

export function corDoItem(item: ItemImovel): CorPonto {
  if (item.red_flags.length > 0) return "vermelho"
  return item.passou_na_etapa1 ? "verde" : "cinza"
}

/** Agrupa por coordenada (5 casas, uns 1 m) e separa quem não tem ponto. Com `soPassaram`, quem não
 * passou na etapa 1 sai das duas listas. */
export function montarMapa(
  itens: ItemImovel[],
  soPassaram: boolean,
): { grupos: GrupoMapa[]; semPonto: ItemImovel[] } {
  const grupos = new Map<string, GrupoMapa>()
  const semPonto: ItemImovel[] = []
  for (const item of itens) {
    if (soPassaram && !item.passou_na_etapa1) continue
    if (item.ponto === null) {
      semPonto.push(item)
      continue
    }
    const { lat, lon } = item.ponto
    const chave = `${lat.toFixed(5)},${lon.toFixed(5)}`
    const grupo = grupos.get(chave)
    if (grupo === undefined) {
      grupos.set(chave, {
        chave,
        lat,
        lon,
        itens: [item],
        cor: corDoItem(item),
        vazado: item.precisao_ponto === "rua",
      })
      continue
    }
    grupo.itens.push(item)
    const cor = corDoItem(item)
    if (FORCA[cor] > FORCA[grupo.cor]) grupo.cor = cor
    grupo.vazado = grupo.vazado && item.precisao_ponto === "rua"
  }
  return { grupos: [...grupos.values()], semPonto }
}

const MOTIVOS: Record<MotivoSemPonto, string> = {
  nao_achado: "endereço não achado no mapa",
  nao_medido: "ainda sem medição de localização",
  sem_mapa_do_estado: "ainda sem mapa deste estado",
  longe_do_que_procura: "longe do que você procura",
}

export function textoMotivoSemPonto(motivo: MotivoSemPonto): string {
  return MOTIVOS[motivo]
}
