"""Estado compartilhado entre os agentes do sistema multiagente (E5)."""

from dataclasses import dataclass, field


@dataclass
class AgentContext:
    pergunta: str
    intencao: str | None = None
    contexto_rag: list[dict] = field(default_factory=list)
    sql_gerado: str | None = None
    validacao_ok: bool | None = None
    motivo_rejeicao: str | None = None
    resultado_execucao: dict | None = None
    erro_execucao: str | None = None
    resposta_final: str = ""
    tentativas: int = 0
    periodo: dict | None = None  # skill de período (skills/periodo)
    comparacao: dict | None = None  # 2017 contra 2018 nos mesmos meses (skills/periodo)
    recorte: dict | None = None  # skill total vs grupo (skills/recorte)
    impedimento: dict | None = None  # skills campo_existe e metrica_indisponivel
    historico: list[str] = field(default_factory=list)
    tempos: dict[str, float] = field(default_factory=dict)  # segundos por etapa
    # memória de conversa: últimos turnos (pergunta, pergunta_interpretada,
    # resposta) e a pergunta como o gestor escreveu, quando a skill
    # continuidade a reescreve em ctx.pergunta
    conversa: list[dict] = field(default_factory=list)
    pergunta_original: str | None = None

    def registrar(self, evento: str) -> None:
        self.historico.append(evento)
