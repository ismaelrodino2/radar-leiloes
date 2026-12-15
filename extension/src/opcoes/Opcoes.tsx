import { useEffect, useState } from "react"
import { criarApiRadar } from "../api"
import { Button } from "../components/ui/button"
import { Input } from "../components/ui/input"
import { Label } from "../components/ui/label"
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
    <div className="mx-auto max-w-lg space-y-6 p-6">
      <span className="text-lg font-semibold" aria-label="Radar de Leilões" role="img">
        Radar<span className="text-marca" aria-hidden="true">.</span>
      </span>
      <h1 className="text-xs font-extrabold tracking-wider uppercase">Radar de Leilões: opções</h1>
      <div className="space-y-2">
        <Label htmlFor="opcoes-url">URL do servidor</Label>
        <Input id="opcoes-url" value={url} onChange={(e) => setUrl(e.target.value)} />
      </div>
      <div className="space-y-2">
        <Label htmlFor="opcoes-token">Token</Label>
        <Input id="opcoes-token" type="password" value={token} onChange={(e) => setToken(e.target.value)} />
      </div>
      <div className="flex gap-2">
        <Button onClick={() => void salvar()}>Salvar</Button>
        <Button variant="outline" onClick={() => void testar()}>
          Testar conexão
        </Button>
      </div>
      <p className="text-sm">{aviso}</p>
    </div>
  )
}
