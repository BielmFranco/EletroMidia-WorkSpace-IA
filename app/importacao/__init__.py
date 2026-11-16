"""Importação de planilhas: ler, mapear, validar, pré-visualizar e gravar.

O fluxo é de duas fases, espelhando o princípio do projeto de separar preparo
de execução: `preparar` lê e valida sem tocar o banco; `executar` grava tudo
numa transação só, a partir do clique de confirmação do usuário.
"""
