import { useEffect, useState } from "react"
import { criarApiRadar } from "../api"
import { lerConfiguracao, URL_PADRAO } from "../config"

export function Opcoes() {
  const [url, setUrl] = useState(URL_PADRAO)
  const [token, setToken] = useState("")
  const [aviso, setAviso] = useState("")

  useEffect(() => {
    void lerConfiguracao().then((c) => {
      setUrl(c.url)
      setToken(c.token)
    })
  }, [])

  async function salvar() {
    await chrome.storage.local.set({ url, token })
    setAviso("Salvo.")
  }

  async function testar() {
    setAviso("Testando...")
    try {
      const base = url.replace(/\/+$/, "")
      const saude = await fetch(`${base}/saude`).catch(() => null)
      if (!saude?.ok) {
        setAviso("servidor do radar fora do ar")
        return
      }
      const fila = await criarApiRadar(url, token).buscarFila()
      setAviso(`Conexão ok. ${fila.length} imóveis na fila.`)
    } catch (e) {
      setAviso(e instanceof Error ? e.message : "erro inesperado")
    }
  }

  return (
    <div style={{ maxWidth: 480, padding: 16, fontFamily: "sans-serif" }}>
      <h1>Radar de Leilões: opções</h1>
      <p>
        <label>
          URL do servidor
          <br />
          <input style={{ width: "100%" }} value={url} onChange={(e) => setUrl(e.target.value)} />
        </label>
      </p>
      <p>
        <label>
          Token
          <br />
          <input
            style={{ width: "100%" }}
            type="password"
            value={token}
            onChange={(e) => setToken(e.target.value)}
          />
        </label>
      </p>
      <button onClick={() => void salvar()}>Salvar</button> <button onClick={() => void testar()}>Testar conexão</button>
      <p>{aviso}</p>
    </div>
  )
}
