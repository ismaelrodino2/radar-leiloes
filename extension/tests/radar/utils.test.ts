import { describe, expect, it } from "vitest"
import { cn } from "@/lib/utils"

// O `components.json` do shadcn aponta `utils` para `@/lib/utils`: o módulo precisa existir.
describe("@/lib/utils", () => {
  it("exporta o cn", () => {
    expect(cn("p-2", false, "text-sm")).toBe("p-2 text-sm")
  })
})
