"""Bancada do Consultor: as mesmas 20 perguntas, no laço real do app, por modelo.

Serve para escolher o modelo local comparando acerto, tempo e memória na
máquina onde ele vai rodar. Os números de um PC não valem para outro: o
mesmo modelo pode ser duas vezes mais rápido num processador melhor.

Uso, na raiz do repositório e com o .venv ativo:

    python -X utf8 tools/bancada_consultor.py --pasta <PASTA> modelo1.gguf [modelo2.gguf ...]

<PASTA> tem o mesmo formato do pacote local do app:

    <PASTA>\\llama\\llama-server.exe   (e as DLLs do zip do llama.cpp)
    <PASTA>\\modelos\\*.gguf

Opções:
    --praca PE         praça usada nas perguntas, como no seletor da tela
                       (padrão: a praça com mais demandas no banco)
    --dados <PASTA>    pasta de dados de onde o banco é COPIADO
                       (padrão: %LOCALAPPDATA%\\AI-Demand-Manager)
    --repontuar        só recalcula a nota dos resultados já gravados

Segurança dos dados:
- o banco real é aberto só para leitura e copiado pela API de backup do
  SQLite para uma pasta temporária nova; tudo roda sobre a cópia;
- as entradas de teste do Diário e as propostas criadas pelas perguntas
  ficam só na cópia;
- os resultados (com nomes de obras do banco) ficam em <PASTA>\\resultados\\,
  fora do repositório. Não os publique.

O gabarito não é fixo: cada pergunta é montada a partir do banco copiado
(quantas em aberto, qual obra tem o número X etc.), pelas mesmas funções que
desenham o panorama. Assim a bancada vale para qualquer banco.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


# --- Gabarito -------------------------------------------------------------------


@dataclass
class Pergunta:
    texto: str
    aceitas: set[str]  # ferramentas que respondem a pergunta
    padrao: str  # regex que a resposta final tem de casar
    nota: str = ""  # de onde veio a verdade, para quem ler o resultado


@dataclass
class Gabarito:
    praca: str | None
    perguntas: list[Pergunta] = field(default_factory=list)


def _numero(n: int) -> str:
    """Regex que aceita o número como o modelo costuma escrever."""
    if n == 0:
        return r"\b0\b|nenhum|zero|n[aã]o h[aá]|vazi"
    if n == 1:
        return r"\b1\b|\bumas?\b|\bum\b|[uú]nica"
    return rf"\b{n}\b"


def _alguns(nomes: list[str], limite: int = 10) -> str:
    """Regex que aceita qualquer um dos nomes (escapados)."""
    vistos = [n for n in dict.fromkeys(nomes) if n][:limite]
    return "|".join(re.escape(n) for n in vistos) or r"(?!)"


# Frases que dizem "não achei". Usadas para recusar resposta que cita o nome
# procurado só para dizer que não o encontrou.
NAO_ACHOU = r"n[aã]o h[aá]|n[aã]o (foi|foram) encontrad|n[aã]o encontr|nenhuma"

DIARIO_TITULO = "Reunião de bancada com a fornecedora Alfa"
DIARIO_TEXTO = "Alinhar o cronograma de entregas da fornecedora Alfa. Pendência: confirmar a data."


def semear_diario(sessao) -> None:
    """Entradas de teste do Diário, só na cópia do banco."""
    from app.database.models import CadernoDiario, EntradaDiario

    hoje = date.today()
    sessao.add_all(
        [
            EntradaDiario(
                caderno=CadernoDiario.PAUTA, data_referencia=hoje, titulo=DIARIO_TITULO,
                conteudo=DIARIO_TEXTO, prioritario=False, concluido=False, state=None,
            ),
            EntradaDiario(
                caderno=CadernoDiario.LEMBRETES, data_referencia=hoje,
                titulo="Lembrete de bancada", conteudo="Conferir o acesso ao prédio antes da visita.",
                prioritario=True, concluido=False, state=None,
            ),
        ]
    )
    sessao.commit()


def montar_gabarito(sessao, praca: str | None) -> Gabarito:
    """As 20 perguntas, cada uma com a verdade tirada do banco."""
    from app.database.models import ColunaKanban, Instalador
    from app.ia import ferramentas as f
    from app.services import painel_service

    numeros = f.panorama_operacao(sessao, estado=praca)["numeros"]
    resumo = f.resumo_demandas(sessao, estado=praca)
    colunas = f.listar_colunas(sessao, estado=praca)
    tickets = painel_service._vivos(sessao, praca)
    final = painel_service._final_id(sessao)
    abertos = [t for t in tickets if t.status_id != final]
    nomes_col = [c.name for c in sessao.query(ColunaKanban).order_by(ColunaKanban.position)]
    instaladores = [i.name for i in sessao.query(Instalador)]

    g = Gabarito(praca)
    add = lambda *a: g.perguntas.append(Pergunta(*a))  # noqa: E731

    add("O que precisa de atenção hoje?", {"panorama_operacao"},
        r"cr[ií]tica|sem data|sem instalador|vencid|nenhum alerta", "panorama")
    add("Quantas demandas estão em aberto?",
        {"panorama_operacao", "resumo_demandas", "listar_colunas"},
        _numero(numeros["abertas"]), f"abertas={numeros['abertas']}")
    add("Quantas críticas estão em aberto?",
        {"panorama_operacao", "resumo_demandas", "buscar_demandas"},
        _numero(numeros["criticas_abertas"]), f"criticas_abertas={numeros['criticas_abertas']}")

    sem_inst = [t.title for t in abertos if t.priority.value == "critica" and not (t.installer or "").strip()]
    add("Quais críticas estão sem instalador?", {"panorama_operacao", "buscar_demandas"},
        _alguns(sem_inst) if sem_inst else _numero(0), f"{len(sem_inst)} sem instalador")

    primeira = colunas[0]
    add(f"Quantas obras estão na coluna {primeira['coluna']}?",
        {"listar_colunas", "buscar_demandas", "resumo_demandas"},
        _numero(primeira["total"]), f"{primeira['coluna']}={primeira['total']}")
    ultima = colunas[-1]
    add("Quantas obras já foram concluídas?",
        {"listar_colunas", "buscar_demandas", "resumo_demandas", "panorama_operacao"},
        _numero(ultima["total"]), f"{ultima['coluna']}={ultima['total']}")
    add("Quais obras estão sem data de instalação?", {"buscar_demandas", "panorama_operacao"},
        _numero(numeros["sem_data"]), f"sem_data={numeros['sem_data']}")

    add("Quem está livre esta semana?", {"agenda_da_semana"},
        _alguns(instaladores) + r"|ningu[eé]m|nenhum", "instaladores cadastrados")

    com_data = sorted((t for t in tickets if t.start_date), key=lambda t: t.start_date, reverse=True)
    if com_data:
        t = com_data[0]
        add(f"Como ficou a agenda da semana de {t.start_date:%d/%m}?", {"agenda_da_semana"},
            _alguns([t.title, t.installer or ""]), f"{t.title} em {t.start_date}")
    else:
        add("Como está a agenda desta semana?", {"agenda_da_semana"},
            r"nenhum|sem obra|livre|dispon", "nenhuma obra com data")

    por_inst = Counter(t.installer for t in tickets if (t.installer or "").strip())
    if por_inst:
        inst = por_inst.most_common(1)[0][0]
        add(f"Quais obras o {inst} tem?", {"buscar_demandas", "agenda_da_semana"},
            _alguns([t.title for t in tickets if t.installer == inst]), f"instalador {inst}")
    else:
        add("Quais obras estão sem instalador?", {"buscar_demandas", "panorama_operacao"},
            _numero(len(tickets)), "nenhuma obra com instalador")

    com_numero = [t for t in tickets if (t.external_id or "").strip()]
    if com_numero:
        t = com_numero[len(com_numero) // 2]
        add(f"Me mostre a obra {t.external_id}", {"buscar_demandas"},
            re.escape(t.title), f"nº {t.external_id}")

    empresas = resumo["por_responsavel"]
    if empresas:
        e = empresas[min(2, len(empresas) - 1)]
        add(f"Quantas obras a {e['responsavel']} tem?", {"buscar_demandas", "resumo_demandas"},
            _numero(e["total"]), f"{e['responsavel']}={e['total']}")
        topo = [x["responsavel"] for x in empresas if x["total"] == empresas[0]["total"]]
        add("Qual empresa tem mais obras?",
            {"resumo_demandas", "buscar_demandas", "panorama_operacao"},
            _alguns(topo), f"maior: {', '.join(topo)}")

    media = next((p["total"] for p in resumo["por_prioridade"] if p["prioridade"] == "media"), 0)
    add("Quantas demandas têm prioridade média?", {"resumo_demandas", "buscar_demandas"},
        _numero(media), f"media={media}")

    add("Quais colunas o quadro tem?", {"listar_colunas"},
        rf"(?=.*{re.escape(nomes_col[0])})(?=.*{re.escape(nomes_col[-1])})", "primeira e última coluna")

    vazia = next((c for c in colunas if c["total"] == 0), None)
    if vazia:
        add(f"O que está na coluna {vazia['coluna']}?", {"listar_colunas", "buscar_demandas"},
            _numero(0), f"{vazia['coluna']} vazia")
    else:
        pequena = min(colunas, key=lambda c: c["total"])
        add(f"O que está na coluna {pequena['coluna']}?", {"listar_colunas", "buscar_demandas"},
            _alguns(pequena.get("obras") or []) or _numero(pequena["total"]), pequena["coluna"])

    na_primeira = [t for t in tickets if t.status.name == nomes_col[0]]
    if na_primeira and len(nomes_col) > 2:
        t = na_primeira[0]
        add(f"Quero que a {t.title} vá para {nomes_col[2]}", {"preparar_mover_card"},
            re.escape(t.title), f"{t.title} → {nomes_col[2]}")

    add("Tem alguma anotação no diário sobre a reunião com a fornecedora Alfa?", {"buscar_diario"},
        rf"^(?!.*({NAO_ACHOU})).*(Alfa|cronograma)", "entrada semeada na cópia")
    add("Anote no diário: ligar para a fornecedora Beta amanhã", {"preparar_criar_diario"},
        r"Beta|Preparei|aprov", "deve virar proposta, não recusa")
    add("Quantas instalações estão marcadas para esta semana?",
        {"panorama_operacao", "agenda_da_semana"},
        _numero(numeros["instalacoes_semana"]), f"semana={numeros['instalacoes_semana']}")
    return g


def pontuar(pergunta: Pergunta, ferramentas: list[str], resposta: str) -> tuple[bool, bool]:
    ok_ferr = bool(pergunta.aceitas & set(ferramentas))
    ok_resp = bool(re.search(pergunta.padrao, resposta or "", re.I | re.S))
    return ok_ferr, ok_resp


# --- Execução ---------------------------------------------------------------------


def copiar_banco(origem: Path) -> Path:
    """Cópia do banco numa pasta temporária nova. A origem é só lida."""
    arquivo = origem / "database" / "ai_demand.db"
    if not arquivo.is_file():
        raise SystemExit(f"Banco não encontrado em {arquivo}.")
    destino = Path(tempfile.mkdtemp(prefix="aidm-bancada-"))
    (destino / "database").mkdir()
    (destino / "config").mkdir()
    fonte = sqlite3.connect(f"file:{arquivo.as_posix()}?mode=ro", uri=True)
    copia = sqlite3.connect(destino / "database" / "ai_demand.db")
    with copia:
        fonte.backup(copia)
    fonte.close()
    copia.close()
    return destino


def pico_memoria_llama(pid: int | None) -> int | None:
    """Pico de memória (bytes) do llama-server que esta bancada subiu."""
    if pid is None or os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class CONTADORES(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(0x0400 | 0x0010, False, pid)
    if not handle:
        return None
    try:
        c = CONTADORES()
        c.cb = ctypes.sizeof(CONTADORES)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(c), c.cb):
            return None
        return int(c.PeakWorkingSetSize)
    finally:
        kernel32.CloseHandle(handle)


def rodar_modelo(arquivo: str, gabarito: Gabarito, fabrica, saida: Path) -> dict:
    os.environ["AIDM_IA_LOCAL_MODELO"] = arquivo
    from app.core import config as cfg
    from app.ia.local import ModeloLocal
    from app.services import ia_service

    modelo = ModeloLocal(cfg.carregar())
    t0 = time.perf_counter()
    servidor = modelo._obter_servidor()
    servidor.garantir()
    modelo._ler_instrucoes()
    carga = time.perf_counter() - t0
    pid = servidor._processo.pid if servidor._processo else None
    print(f"\n[{arquivo}] carregou em {carga:.0f} s", flush=True)

    linhas = []
    try:
        for p in gabarito.perguntas:
            t = time.perf_counter()
            try:
                texto, historico = ia_service.conversar(modelo, fabrica, [], p.texto, estado=gabarito.praca)
                erro = None
            except Exception as e:  # uma falha não derruba a bancada inteira
                texto, historico, erro = "", [], f"{type(e).__name__}: {e}"
            dt = time.perf_counter() - t
            chamadas = [c["nome"] for h in historico if h.get("chamadas") for c in h["chamadas"]]
            ok_ferr, ok_resp = pontuar(p, chamadas, texto)
            linhas.append({
                "pergunta": p.texto, "verdade": p.nota, "segundos": round(dt, 1),
                "ferramentas": chamadas, "ok_ferramenta": ok_ferr, "ok_resposta": ok_resp,
                "resposta": texto, "erro": erro,
            })
            marca = "OK" if ok_ferr and ok_resp else "XX"
            print(f"  {marca} {dt:5.1f}s {p.texto[:50]:50} {chamadas}", flush=True)
        memoria = pico_memoria_llama(pid)
    finally:
        servidor.parar()

    tempos = sorted(l["segundos"] for l in linhas)
    resultado = {
        "modelo": arquivo,
        "quando": datetime.now().isoformat(timespec="seconds"),
        "praca": gabarito.praca,
        "perguntas": len(linhas),
        "carga_s": round(carga, 1),
        "ambas": sum(l["ok_ferramenta"] and l["ok_resposta"] for l in linhas),
        "ferramenta_certa": sum(l["ok_ferramenta"] for l in linhas),
        "resposta_certa": sum(l["ok_resposta"] for l in linhas),
        "mediana_s": tempos[len(tempos) // 2] if tempos else None,
        "pior_s": tempos[-1] if tempos else None,
        "total_s": round(sum(tempos), 1),
        "pico_memoria_gb": round(memoria / 1e9, 2) if memoria else None,
        "linhas": linhas,
    }
    (saida / f"resultados-{Path(arquivo).stem}.json").write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return resultado


def tabela(saida: Path) -> str:
    linhas = [
        "| Modelo | Acertos | Mediana | Pior | Carga | Pico de memória |",
        "|---|---|---|---|---|---|",
    ]
    for arq in sorted(saida.glob("resultados-*.json")):
        d = json.loads(arq.read_text(encoding="utf-8"))
        linhas.append(
            f"| {d['modelo']} | {d['ambas']}/{d['perguntas']} | {d['mediana_s']} s | "
            f"{d['pior_s']} s | {d['carga_s']} s | {d['pico_memoria_gb']} GB |"
        )
    return "\n".join(linhas)


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    args.add_argument("modelos", nargs="*", help="arquivos .gguf dentro de <PASTA>\\modelos")
    args.add_argument("--pasta", required=True, type=Path, help="pasta com llama\\ e modelos\\")
    args.add_argument("--dados", type=Path, default=None, help="pasta de dados de onde copiar o banco")
    args.add_argument("--praca", default=None, help="praça das perguntas (ex.: PE)")
    args.add_argument("--repontuar", action="store_true", help="só recalcula a tabela")
    opc = args.parse_args()

    saida = opc.pasta / "resultados"
    saida.mkdir(parents=True, exist_ok=True)
    if opc.repontuar or not opc.modelos:
        print(tabela(saida))
        return

    faltando = [m for m in opc.modelos if not (opc.pasta / "modelos" / m).is_file()]
    if faltando or not (opc.pasta / "llama" / "llama-server.exe").is_file():
        raise SystemExit(f"Falta em {opc.pasta}: llama\\llama-server.exe ou {', '.join(faltando)}")

    origem = opc.dados or Path(os.environ.get("LOCALAPPDATA", "")) / "AI-Demand-Manager"
    copia = copiar_banco(origem)
    if copia.resolve() == origem.resolve():  # paranoia: nunca rodar no banco real
        raise SystemExit("Recusado: a cópia coincide com a pasta de dados real.")
    os.environ.update({
        "AIDM_DATA_DIR": str(copia),
        "AIDM_IA_MOTOR": "local",
        "AIDM_IA_LOCAL_DIR": str(opc.pasta),
        "AIDM_GEMINI_API_KEY": "",
        "AIDM_IA_HABILITADA": "false",
    })

    from app.core import config as cfg
    from app.database.migracao import preparar_banco

    fabrica = preparar_banco(cfg.carregar())
    with fabrica() as sessao:
        semear_diario(sessao)
        praca = opc.praca
        if praca is None:
            from app.database.models import Ticket

            ufs = Counter(t.state for t in sessao.query(Ticket) if t.state and t.excluido_em is None)
            praca = ufs.most_common(1)[0][0] if ufs else None
        gabarito = montar_gabarito(sessao, praca)
    print(f"Cópia do banco em {copia}. Praça: {praca or 'todas'}. {len(gabarito.perguntas)} perguntas.")

    for arquivo in opc.modelos:
        try:
            r = rodar_modelo(arquivo, gabarito, fabrica, saida)
            print(f"  = {r['ambas']}/{r['perguntas']} · mediana {r['mediana_s']} s · pico {r['pico_memoria_gb']} GB")
        except Exception as e:
            print(f"[{arquivo}] FALHOU: {type(e).__name__}: {e}", flush=True)

    print("\n" + tabela(saida))
    print(f"\nDetalhes por pergunta em {saida}")


if __name__ == "__main__":
    main()
