"""Testes de ponta a ponta (E2E) com Playwright.

O navegador usa a interface web de verdade (/ui/) contra a API rodando com
banco SQLite. Os seletores usam somente atributos data-testid, e as
verificações usam `expect`, que espera o elemento ficar pronto
(sem sleeps fixos, evitando testes instáveis).

Cenários:
1. Caminho crítico (happy path): login -> lista -> cadastro -> movimentação
   -> verificação do feedback e do estoque na tela.
2. Login com senha errada (fluxo de erro).
3. Acesso a página protegida sem login é bloqueado (permissão).
4. Cadastro com dados inválidos mostra erro e não cria o produto.
5. Saída maior que o estoque é recusada e o estoque não muda.
6. Logout encerra a sessão e bloqueia o acesso de novo.
"""

import re

import pytest
from playwright.sync_api import Page, expect

from app.config import settings

pytestmark = [pytest.mark.e2e, pytest.mark.usefixtures("evidencia")]


def fazer_login(page: Page, usuario=None, senha=None):
    page.goto("/ui/login.html")
    page.get_by_test_id("campo-usuario").fill(usuario or settings.admin_usuario)
    page.get_by_test_id("campo-senha").fill(senha or settings.admin_senha)
    page.get_by_test_id("botao-entrar").click()


def linha_do_produto(page: Page, nome: str):
    return page.get_by_test_id("linha-produto").filter(
        has=page.get_by_test_id("produto-nome").get_by_text(nome, exact=True)
    )


# ---------- 1. Caminho crítico completo ----------

def test_caminho_critico_login_cadastro_e_movimentacao(page: Page):
    # Login -> redirecionamento para a lista de produtos
    fazer_login(page)
    expect(page).to_have_url(re.compile(r"/ui/$"))
    expect(page.get_by_test_id("usuario-logado")).to_have_text(settings.admin_usuario)
    expect(page.get_by_test_id("lista-vazia")).to_be_visible()

    # Cadastro de produto
    page.get_by_test_id("nav-novo").click()
    expect(page).to_have_url(re.compile(r"/ui/novo\.html$"))
    page.get_by_test_id("campo-nome").fill("Caderno 200 folhas")
    page.get_by_test_id("campo-descricao").fill("Capa dura")
    page.get_by_test_id("campo-preco").fill("24.90")
    page.get_by_test_id("campo-quantidade").fill("10")
    page.get_by_test_id("botao-salvar").click()

    # Volta para a lista com mensagem de sucesso e o produto na tabela
    expect(page).to_have_url(re.compile(r"/ui/\?msg="))
    expect(page.get_by_test_id("mensagem")).to_have_text(
        'Produto "Caderno 200 folhas" cadastrado com sucesso.'
    )
    linha = linha_do_produto(page, "Caderno 200 folhas")
    expect(linha.get_by_test_id("produto-quantidade")).to_have_text("10")
    expect(linha.get_by_test_id("produto-preco")).to_contain_text("24,90")

    # Movimentação: saída de 3 unidades
    linha.get_by_test_id("botao-movimentar").click()
    expect(page).to_have_url(re.compile(r"/ui/movimentar\.html\?id=\d+$"))
    expect(page.get_by_test_id("estoque-atual")).to_have_text("Estoque atual: 10 unidade(s)")
    page.get_by_test_id("campo-tipo").select_option("saida")
    page.get_by_test_id("campo-quantidade").fill("3")
    page.get_by_test_id("botao-confirmar").click()

    # Feedback em tela
    expect(page.get_by_test_id("mensagem")).to_have_text(
        'Saída registrada. Estoque de "Caderno 200 folhas": 7 unidade(s).'
    )
    expect(page.get_by_test_id("mensagem")).to_have_class(re.compile("sucesso"))
    expect(page.get_by_test_id("estoque-atual")).to_have_text("Estoque atual: 7 unidade(s)")

    # A lista reflete o novo estoque (dado persistido no banco)
    page.get_by_test_id("nav-produtos").click()
    expect(linha_do_produto(page, "Caderno 200 folhas").get_by_test_id("produto-quantidade")).to_have_text("7")


# ---------- 2. Login inválido ----------

def test_login_com_senha_errada_mostra_erro_e_nao_entra(page: Page):
    fazer_login(page, senha="senha-errada")

    expect(page.get_by_test_id("mensagem")).to_have_text(
        "Não foi possível entrar: Usuário ou senha inválidos"
    )
    expect(page.get_by_test_id("mensagem")).to_have_class(re.compile("erro"))
    expect(page).to_have_url(re.compile(r"/ui/login\.html"))


# ---------- 3. Bloqueio de acesso sem login ----------

def test_acesso_sem_login_redireciona_para_login(page: Page):
    page.goto("/ui/novo.html")

    expect(page).to_have_url(re.compile(r"/ui/login\.html\?next=%2Fui%2Fnovo\.html"))
    expect(page.get_by_test_id("mensagem")).to_have_text("Faça login para continuar.")

    # Depois de entrar, volta para a página que tentou acessar
    page.get_by_test_id("campo-usuario").fill(settings.admin_usuario)
    page.get_by_test_id("campo-senha").fill(settings.admin_senha)
    page.get_by_test_id("botao-entrar").click()
    expect(page).to_have_url(re.compile(r"/ui/novo\.html$"))


# ---------- 4. Cadastro com dados inválidos ----------

def test_cadastro_com_preco_negativo_mostra_erro_e_nao_cria(page: Page):
    fazer_login(page)
    expect(page).to_have_url(re.compile(r"/ui/$"))

    page.get_by_test_id("nav-novo").click()
    page.get_by_test_id("campo-nome").fill("Produto inválido")
    page.get_by_test_id("campo-preco").fill("-5")
    page.get_by_test_id("botao-salvar").click()

    expect(page.get_by_test_id("mensagem")).to_contain_text("Não foi possível cadastrar: preco")
    expect(page.get_by_test_id("mensagem")).to_have_class(re.compile("erro"))
    expect(page).to_have_url(re.compile(r"/ui/novo\.html$"))

    page.get_by_test_id("nav-produtos").click()
    expect(page.get_by_test_id("lista-vazia")).to_be_visible()


# ---------- 5. Estoque insuficiente ----------

def test_saida_maior_que_estoque_e_recusada(page: Page, api):
    produto = api.post("/produtos", json={"nome": "Borracha", "preco": 1.5, "quantidade": 2}).json()

    fazer_login(page)
    expect(page).to_have_url(re.compile(r"/ui/$"))
    page.goto(f"/ui/movimentar.html?id={produto['id']}")
    expect(page.get_by_test_id("estoque-atual")).to_have_text("Estoque atual: 2 unidade(s)")

    page.get_by_test_id("campo-tipo").select_option("saida")
    page.get_by_test_id("campo-quantidade").fill("5")
    page.get_by_test_id("botao-confirmar").click()

    expect(page.get_by_test_id("mensagem")).to_have_text("Não foi possível registrar: Estoque insuficiente")
    expect(page.get_by_test_id("mensagem")).to_have_class(re.compile("erro"))
    expect(page.get_by_test_id("estoque-atual")).to_have_text("Estoque atual: 2 unidade(s)")


# ---------- 6. Logout ----------

def test_logout_encerra_sessao(page: Page):
    fazer_login(page)
    expect(page).to_have_url(re.compile(r"/ui/$"))

    page.get_by_test_id("botao-sair").click()
    expect(page).to_have_url(re.compile(r"/ui/login\.html$"))

    # Sem sessão, a página protegida volta a ser bloqueada
    page.goto("/ui/")
    expect(page).to_have_url(re.compile(r"/ui/login\.html\?next="))
