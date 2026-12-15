import "../radar/index.css"
import { createRoot } from "react-dom/client"
import { Opcoes } from "./Opcoes"

const raiz = document.getElementById("raiz")
if (raiz) createRoot(raiz).render(<Opcoes />)
