import "../radar/index.css"
import { createRoot } from "react-dom/client"
import { Popup } from "./Popup"

const raiz = document.getElementById("raiz")
if (raiz) createRoot(raiz).render(<Popup />)
