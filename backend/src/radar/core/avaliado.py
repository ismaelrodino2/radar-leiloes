from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from radar.core.achados import Achado, Fonte, ResultadoRegra, combinar
from radar.core.achados_ia import achados_ia_que_contam
from radar.core.documentos import StatusDocumento
from radar.core.edital import DadosEdital
from radar.core.estado import EstadoImovel, Verificacao
from radar.core.fila import pode_entrar_na_fila
from radar.core.funil import ResultadoEtapa1
from radar.core.regras import Regra

FONTES_DA_IA = frozenset({Fonte.MATRICULA_IA, Fonte.EDITAL_IA})


@dataclass(frozen=True)
class ImovelAvaliado:
    resultado: ResultadoEtapa1
    estado: EstadoImovel
    verificacao: Verificacao | None
    verificacao_antiga: bool
    # O CSV mudou depois da leitura `ok`: o imóvel voltou para a fila, e o estado ainda é o da
    # página velha.
    dados_mudaram: bool = False
    # Último download da matrícula (None: nunca tentado) e dados lidos do edital baixado.
    status_matricula: StatusDocumento | None = None
    edital: DadosEdital | None = None
    # Código do edital que `edital` veio (None sem edital).
    codigo_edital: str | None = None
    # O que o usuário anotou: acompanhar, valor de mercado (e o desconto real que ele gera) e o
    # achado de ocupação da anotação mais recente que marcou algo.
    acompanhado: bool = False
    valor_mercado: Decimal | None = None
    desconto_real: Decimal | None = None
    achado_ocupacao: Achado | None = None
    # O que a IA leu na matrícula e no edital (já conferido contra o texto), a data da certidão
    # da matrícula (só quando aparece no texto lido) e o modelo que a leu.
    achados_ia: tuple[Achado, ...] = ()
    data_certidao: date | None = None
    analisada_por: str | None = None
    # A nota (0 a 1) que o código deu à leitura da matrícula e os motivos; None sem nota.
    confianca: Decimal | None = None
    motivos_confianca: tuple[str, ...] = ()

    @property
    def achados_da_visita(self) -> tuple[Achado, ...]:
        return self.verificacao.achados if self.verificacao is not None else ()

    @property
    def achados_do_usuario(self) -> tuple[Achado, ...]:
        return (self.achado_ocupacao,) if self.achado_ocupacao is not None else ()

    @property
    def achados_por_fonte(self) -> tuple[Achado, ...]:
        """Cada achado com a sua fonte (etapa 1, visita, IA e anotações), na ordem das regras.

        Nada é escondido: a página que diz "não há gravame" fica ao lado da matrícula lida por IA
        que achou penhora.
        """
        todos = (
            *self.resultado.achados,
            *self.achados_da_visita,
            *self.achados_ia,
            *self.achados_do_usuario,
        )
        ordem = list(Regra)
        return tuple(sorted(todos, key=lambda a: ordem.index(a.regra)))

    @property
    def _achados_que_contam(self) -> tuple[Achado, ...]:
        return (
            *self.resultado.achados,
            *self.achados_da_visita,
            *achados_ia_que_contam(self.achados_ia, self.achado_ocupacao),
            *self.achados_do_usuario,
        )

    @property
    def achados(self) -> dict[Regra, Achado]:
        """Etapa 1, visita, IA e anotações, combinados: por regra, o achado mais grave.

        Da IA, só o que entra na decisão do estado (`achados_ia_que_contam`).
        """
        return combinar(self._achados_que_contam)

    def fonte_so_da_ia(self, regra: Regra) -> Fonte | None:
        """A fonte de IA, quando só a leitura por IA achou problema nessa regra; senão None."""
        acharam = {
            a.fonte
            for a in self._achados_que_contam
            if a.regra is regra and a.resultado is ResultadoRegra.ACHOU
        }
        if len(acharam) == 1 and acharam <= FONTES_DA_IA:
            return next(iter(acharam))
        return None

    @property
    def pode_verificar(self) -> bool:
        """O pedido de "verificar de novo" só vale para quem a fila visita (mesma regra)."""
        return pode_entrar_na_fila(
            passou=self.resultado.passou,
            ativo=self.estado is not EstadoImovel.SAIU_DA_LISTA,
            link=self.resultado.imovel.link,
        )

    def _acharam(self) -> list[Achado]:
        """Achados combinados que acharam problema, na ordem das regras.

        Combinar fica com o mais grave: uma anotação "desocupado" nunca apaga o "ocupado" de uma
        fonte (R6); a anotação fica ao lado, nos achados do detalhe.
        """
        achados = self.achados
        return [
            achados[regra]
            for regra in Regra
            if regra in achados and achados[regra].resultado is ResultadoRegra.ACHOU
        ]

    def red_flags(self, ligadas: AbstractSet[Regra]) -> tuple[Achado, ...]:
        """Regras ligadas que acharam problema (etapa 1, visita e anotações), com fonte e nota."""
        return tuple(a for a in self._acharam() if a.regra in ligadas)

    def alertas(self, ligadas: AbstractSet[Regra]) -> tuple[Regra, ...]:
        """Regras desligadas que acharam problema: avisam, mas não reprovam (spec 8.3)."""
        return tuple(a.regra for a in self._acharam() if a.regra not in ligadas)
