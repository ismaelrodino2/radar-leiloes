import type { AchadoDetalhe, Configuracao, DetalheImovel, ItemImovel } from "../../src/radar/api"

// Dados fictícios escritos à mão, no formato que a API devolve.

export const ITEM: ItemImovel = {
  numero: "1000000000001",
  cidade: "PORTO ALEGRE",
  bairro: "CENTRO",
  modalidade: "Venda Direta Online",
  preco: "150000.00",
  rotulo_preco: "preço",
  caixa_necessario: "60300.00",
  sobra: "700.00",
  so_pela_folga: false,
  desconto: "20.00",
  desconto_real: null,
  estado: "cabe_no_caixa",
  motivos: [],
  alertas: [],
  red_flags: [],
  informativos: [],
  acompanhado: false,
  verificacao_antiga: false,
  dados_mudaram: false,
  link: "https://venda-imoveis.caixa.gov.br/exemplo?n=1000000000001",
}

export const ITEM_FOLGA: ItemImovel = {
  ...ITEM,
  numero: "1000000000002",
  sobra: "-1500.00",
  so_pela_folga: true,
}

const ACHADO_GRAVAME: AchadoDetalhe = {
  regra: "gravame",
  resultado: "passou",
  fonte: "página da Caixa",
  nota: null,
  ligada: true,
}

const ACHADO_OCUPADO: AchadoDetalhe = {
  regra: "ocupado",
  resultado: "nao_verificado",
  fonte: "descrição do CSV",
  nota: "nota de exemplo",
  ligada: false,
}

export const DETALHE: DetalheImovel = {
  ...ITEM,
  estado: "verificado",
  caixa: [
    { parcela: "Entrada", valor: "30000.00", origem: "CSV + preferência" },
    { parcela: "ITBI", valor: "4500.00", origem: "parâmetro seu" },
    { parcela: "Registro", valor: "1500.00", origem: "parâmetro seu" },
    { parcela: "Comissão do leiloeiro", valor: "0.00", origem: "parâmetro seu" },
    { parcela: "Reserva para dívidas", valor: "15000.00", origem: "regra conservadora" },
    { parcela: "Manutenção (12 meses)", valor: "9300.00", origem: "parâmetro seu" },
  ],
  historico: [
    { evento: "entrou", registrado_em: "2026-12-01T13:00:00+00:00", preco: "160000.00", desconto: "15.00" },
    { evento: "mudou", registrado_em: "2026-12-10T13:00:00+00:00", preco: "150000.00", desconto: "20.00" },
  ],
  achados: [ACHADO_GRAVAME, ACHADO_OCUPADO],
  achados_por_fonte: [ACHADO_GRAVAME, ACHADO_OCUPADO],
  pendencias: ["matrícula atualizada no cartório", "ocupação: confira", "valor de mercado"],
  motivos_de_interesse: ["cabe no seu caixa com sobra de R$ 700,00", "aceita financiamento"],
  fotos: ["https://venda-imoveis.caixa.gov.br/fotos/EXEMPLO1.jpg"],
  edital: {
    codigo: "EL00000000CPAEX",
    data_1o_leilao: "2027-02-01T10:00:00-03:00",
    data_2o_leilao: null,
    site: "www.leiloeiro-exemplo.test/leilao",
    leiloeiro: null,
    url_caixa: "https://venda-imoveis.caixa.gov.br/editais/EL00000000CPAEX.PDF",
  },
  matricula: {
    status: "baixado",
    url_caixa: "https://venda-imoveis.caixa.gov.br/editais/matricula/RS/1000000000001.pdf",
    disponivel_local: true,
    data_certidao: null,
    analisada_por: null,
    confianca: null,
    confianca_baixa: false,
    motivos_confianca: [],
  },
  anotacoes: [
    {
      id: 1,
      data: "2026-12-10",
      texto: "passei na frente, parece vazio",
      ocupacao: "desocupado",
      criada_em: "2026-12-10T15:00:00+00:00",
    },
  ],
  valor_mercado: null,
  pode_verificar: true,
}

/** A matrícula lida por IA não achou o trecho no texto: fica "não verificado", ao lado da página. */
export const DETALHE_COM_IA: DetalheImovel = {
  ...DETALHE,
  estado: "nao_verificado",
  achados_por_fonte: [
    ACHADO_GRAVAME,
    {
      regra: "gravame",
      resultado: "nao_verificado",
      fonte: "matrícula, lida por IA",
      nota: "trecho não encontrado no texto da matrícula",
      ligada: true,
    },
  ],
  matricula: { ...DETALHE.matricula, data_certidao: "2026-08-28", analisada_por: "ollama:qwen3:8b" },
}

export const CONFIG: Configuracao = {
  preferencias: {
    caixa_disponivel: "61000.00",
    cidades: ["CANOAS", "PORTO ALEGRE"],
    preco_minimo: "50000.00",
    preco_maximo: "300000.00",
    desconto_minimo: "10.00",
    financiar: true,
    percentual_financiado: "80.00",
  },
  custos: {
    itbi_percentual_padrao: "3.00",
    itbi_por_cidade: { CANOAS: "2.50" },
    registro_percentual: "1.00",
    comissao_leiloeiro_percentual: "5.00",
    manutencao_mensal: "775.00",
  },
  regras: {
    perfil: "conservador",
    alterado: false,
    ligadas: ["gravame", "ocupado"],
    folga_caixa_percentual: "0.00",
    area_minima_m2: "30.00",
  },
}

/** A leitura por IA saiu com nota abaixo do limiar: a página diz para conferir no PDF. */
export const DETALHE_COM_IA_CONFIANCA_BAIXA: DetalheImovel = {
  ...DETALHE_COM_IA,
  matricula: {
    ...DETALHE_COM_IA.matricula,
    confianca: "0.60",
    confianca_baixa: true,
    motivos_confianca: ["trecho do R-9 não encontrado"],
  },
}
