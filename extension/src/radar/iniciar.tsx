import { createRoot, type Root } from "react-dom/client"
import { lerConfiguracao as lerConexaoDoChrome, type Configuracao as Conexao } from "../config"
import { criarApiPagina, type ApiPagina } from "./api"
import { App, Moldura } from "./App"
import { Erro } from "./telas/Erro"

/** Lê URL e token das opções e monta a página; se nem isso der certo, mostra a tela de erro. */
export async function iniciar(
  elemento: HTMLElement,
  lerConexao: () => Promise<Conexao> = lerConexaoDoChrome,
  criarApi: (url: string, token: string) => ApiPagina = criarApiPagina,
): Promise<Root> {
  const raiz = createRoot(elemento)
  try {
    const { url, token } = await lerConexao()
    raiz.render(<App api={criarApi(url, token)} />)
  } catch (e) {
    raiz.render(
      <Moldura>
        <Erro erro={e} />
      </Moldura>,
    )
  }
  return raiz
}
