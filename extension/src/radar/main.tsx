import { createRoot } from "react-dom/client"
import { lerConfiguracao as lerConexao } from "../config"
import { criarApiPagina } from "./api"
import { App } from "./App"
import "./index.css"

const raiz = document.getElementById("raiz")
if (raiz) {
  void lerConexao().then(({ url, token }) => {
    createRoot(raiz).render(<App api={criarApiPagina(url, token)} />)
  })
}
