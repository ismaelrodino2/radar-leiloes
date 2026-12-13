import type { Progresso } from "../tipos"

export function textoProgresso(p: Progresso): string {
  return `${p.feitos} de ${p.total} verificados`
}
