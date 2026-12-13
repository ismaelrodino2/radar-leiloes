import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { ApiPagina } from "./api";
import { mensagemDe } from "./componentes";

/** Manda por e-mail o resultado da última verificação e mostra se deu certo. */
export function BotaoEmail({ api }: { api: ApiPagina }) {
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState("");

  async function enviar() {
    setEnviando(true);
    setAviso("");
    try {
      const envio = await api.enviarEmailDaVerificacao();
      setAviso(
        envio.ok
          ? "e-mail enviado"
          : (envio.erro ?? "não foi possível enviar o e-mail"),
      );
    } catch (e) {
      setAviso(mensagemDe(e));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="flex items-center gap-2">
      <Button
        variant="outline"
        disabled={enviando}
        onClick={() => void enviar()}
      >
        enviar por e-mail
      </Button>
      {aviso && <span className="text-sm">{aviso}</span>}
    </div>
  );
}
