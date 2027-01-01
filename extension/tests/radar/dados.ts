import type {
  AchadoDetalhe,
  Configuracao,
  DetalheImovel,
  ItemImovel,
  LocalizacaoDetalhe,
} from "../../src/radar/api"

// Dados fictícios escritos à mão, no formato que a API devolve.

export const ITEM: ItemImovel = {
  numero: "1000000000001",
  cidade: "Vila Aurora",
  uf: "SP",
  bairro: "CENTRO",
  modalidade: "Venda Direta Online",
  preco: "150000.00",
  rotulo_preco: "preço",
  fonte: "caixa",
  site: "Caixa",
  leilao_em: null,
  lance_inicial: null,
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
  nota_localizacao: null,
  localizacao_fraca: false,
  nota_provisoria: false,
  novidade: null,
  queda_percentual: null,
  fotos: [],
  ponto: null,
  precisao_ponto: null,
  motivo_sem_ponto: "nao_medido",
  passou_na_etapa1: true,
  texto_precisao: null,
  quase_passou: false,
  falta_caixa: null,
  novo_na_lista: false,
}

const ATRIBUICAO = "Mapas: © colaboradores do OpenStreetMap (ODbL); IBGE, Censo 2022; IPH/UFRGS (CC BY 4.0)."
const AVISO = "Estudo e triagem, não assessoria jurídica nem financeira."

/** Sem os mapas do IBGE: sem nota, mas com o link do Google Maps. */
export const LOCALIZACAO_NAO_MEDIDA: LocalizacaoDetalhe = {
  nota: null,
  fraca: false,
  parcial: false,
  precisao: null,
  texto_precisao: "Localização ainda não medida.",
  parcelas: [],
  google_maps: "https://www.google.com/maps/search/?api=1&query=RUA%20INVENTADA%2C%20N.%2010",
  atribuicao: ATRIBUICAO,
  aviso: AVISO,
  aviso_calibracao: null,
}

/** O exemplo da spec: nota −3, fraca, medida pelo número (números inventados). */
export const LOCALIZACAO_FRACA: LocalizacaoDetalhe = {
  ...LOCALIZACAO_NAO_MEDIDA,
  nota: -3,
  fraca: true,
  precisao: "numero",
  texto_precisao: "Endereço achado pelo número.",
  parcelas: [
    { sinal: "comercio", faixa: "comercio_bom", pontos: 1, texto: "42 comércios a até 1 km (OpenStreetMap)" },
    { sinal: "vila", faixa: "vila_ate_100", pontos: -2, texto: "Vila a 80 m (IBGE 2022)" },
    { sinal: "enchente", faixa: "enchente_dentro", pontos: -1, texto: "Alagou em maio de 2024 (IPH/UFRGS)" },
    { sinal: "renda", faixa: "renda_baixa", pontos: -1, texto: "Renda do setor: 0,7 da mediana da cidade (IBGE 2022)" },
    { sinal: "setor", faixa: "setor_urbano", pontos: 0, texto: "Setor urbano (IBGE 2022)" },
  ],
  aviso_calibracao: "Nota provisória, ainda não calibrada.",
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
    url: "https://venda-imoveis.caixa.gov.br/editais/matricula/RS/1000000000001.pdf",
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
  localizacao: LOCALIZACAO_NAO_MEDIDA,
  endereco: "RUA EXEMPLO, N. 10",
  aceita_financiamento: true,
  financiamento_preferido: "80.00",
  passou_na_etapa1: true,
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
    estados: {
      RS: [{ codigo: "4399001", nome: "Vila Aurora" }],
      SP: [],
    },
    ufs_disponiveis: ["MG", "RS", "SP"],
    preco_minimo: "50000.00",
    preco_maximo: "300000.00",
    desconto_minimo: "10.00",
    financiar: true,
    percentual_financiado: "80.00",
  },
  custos: {
    itbi_percentual_padrao: "3.00",
    itbi_por_municipio: [{ codigo: "4399001", nome: "Vila Aurora", uf: "RS", percentual: "2.50" }],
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
  // Três faixas bastam para a tela; a API manda todas.
  localizacao: {
    limite: -2,
    pontos: { vila_dentro: -3, vila_longe: 0, enchente_dentro: -1 },
    faixas: [
      { faixa: "vila_dentro", sinal: "vila", rotulo_sinal: "Vila", rotulo: "dentro de vila", padrao: -3 },
      { faixa: "vila_longe", sinal: "vila", rotulo_sinal: "Vila", rotulo: "vila mais longe", padrao: 0 },
      {
        faixa: "enchente_dentro",
        sinal: "enchente",
        rotulo_sinal: "Enchente de 2024",
        rotulo: "alagou em 2024",
        padrao: -1,
      },
    ],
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

/** Um lote do Mega Leilões: a extensão não o visita, e os dados do leilão vêm da página do lote. */
export const DETALHE_MEGA: DetalheImovel = {
  ...DETALHE,
  numero: "MEGA-1",
  modalidade: "Leilão condicionado",
  rotulo_preco: "valor alvo",
  fonte: "mega",
  site: "Mega Leilões",
  leilao_em: "2027-01-12T11:50:00-03:00",
  lance_inicial: "117800.00",
  link: "https://www.megaleiloes.com.br/imoveis/apartamentos/sp/vila-aurora/teste-x1",
  edital: null,
  pode_verificar: false,
  matricula: {
    ...DETALHE.matricula,
    status: "indisponivel",
    url: "https://cdn1.megaleiloes.com.br/batches/1/megaleiloes_matricula_X1.pdf",
  },
}
