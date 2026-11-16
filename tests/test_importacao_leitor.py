"""Leitor de planilhas: .xlsx e .csv, e recusa de lixo."""

from __future__ import annotations

import io
from datetime import date

import pytest
from openpyxl import Workbook

from app.core.exceptions import DadosInvalidos
from app.importacao import leitor


def _xlsx(linhas: list[list[object]]) -> bytes:
    wb = Workbook()
    aba = wb.active
    for linha in linhas:
        aba.append(linha)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def test_le_xlsx_cabecalho_e_linhas() -> None:
    conteudo = _xlsx([["Titulo", "Resp"], ["Trocar lampada", "Ana"]])

    tabela = leitor.ler("demandas.xlsx", conteudo)

    assert tabela.cabecalhos == ["Titulo", "Resp"]
    assert tabela.linhas == [["Trocar lampada", "Ana"]]


def test_xlsx_data_vira_iso() -> None:
    conteudo = _xlsx([["Prazo"], [date(2026, 11, 16)]])

    tabela = leitor.ler("p.xlsx", conteudo)

    assert tabela.linhas == [["2026-11-16"]]


def test_xlsx_inteiro_sem_ponto_zero() -> None:
    conteudo = _xlsx([["Codigo"], [42]])

    tabela = leitor.ler("p.xlsx", conteudo)

    assert tabela.linhas == [["42"]]


def test_le_csv_virgula() -> None:
    conteudo = "Titulo,Resp\nTrocar lampada,Ana\n".encode("utf-8")

    tabela = leitor.ler("demandas.csv", conteudo)

    assert tabela.cabecalhos == ["Titulo", "Resp"]
    assert tabela.linhas == [["Trocar lampada", "Ana"]]


def test_le_csv_ponto_e_virgula() -> None:
    conteudo = "Titulo;Resp\nTrocar;Ana\n".encode("utf-8")

    tabela = leitor.ler("demandas.csv", conteudo)

    assert tabela.cabecalhos == ["Titulo", "Resp"]
    assert tabela.linhas == [["Trocar", "Ana"]]


def test_csv_com_bom_do_excel() -> None:
    conteudo = "﻿Titulo,Resp\nX,Y\n".encode("utf-8")

    tabela = leitor.ler("demandas.csv", conteudo)

    assert tabela.cabecalhos == ["Titulo", "Resp"]


def test_linha_vazia_e_ignorada() -> None:
    conteudo = "Titulo\nA\n\nB\n".encode("utf-8")

    tabela = leitor.ler("p.csv", conteudo)

    assert tabela.linhas == [["A"], ["B"]]


def test_formato_nao_suportado_recusado() -> None:
    with pytest.raises(DadosInvalidos):
        leitor.ler("planilha.xls", b"qualquer")


def test_arquivo_vazio_recusado() -> None:
    with pytest.raises(DadosInvalidos):
        leitor.ler("p.csv", b"")


def test_xlsx_corrompido_recusado() -> None:
    with pytest.raises(DadosInvalidos):
        leitor.ler("p.xlsx", b"isto nao e um zip de xlsx")


def test_cabecalho_com_coluna_sem_nome_recusado() -> None:
    conteudo = _xlsx([["Titulo", None], ["A", "B"]])

    with pytest.raises(DadosInvalidos):
        leitor.ler("p.xlsx", conteudo)


def test_cabecalho_repetido_recusado() -> None:
    conteudo = "Titulo,Titulo\nA,B\n".encode("utf-8")

    with pytest.raises(DadosInvalidos):
        leitor.ler("p.csv", conteudo)
