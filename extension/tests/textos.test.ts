import { expect, it } from "vitest"
import { textoProgresso } from "../src/popup/textos"

it("textoProgresso", () => expect(textoProgresso({ total: 5, feitos: 3, atual: "1" })).toBe("3 de 5 verificados"))
