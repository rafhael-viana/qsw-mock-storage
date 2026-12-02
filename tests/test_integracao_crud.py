"""Testes de integração do CRUD de produtos e das validações da API.

Complementa tests/test_integracao.py. Aqui a requisição percorre a
aplicação inteira: rota HTTP -> validação (Pydantic) -> regra -> banco
SQLite temporário. Nenhum dublê de teste é usado.

Cobertura:
- health check e redirecionamento da raiz para a interface web
- listagem de produtos
- atualização parcial (PATCH)
- remoção (DELETE)
- respostas 404 para produto inexistente
- respostas 422 para dados inválidos
- fluxo completo de movimentações consecutivas
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import database
import app.main as main
from tests.apoio import autenticar


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Banco SQLite temporário, recriado a cada teste
    caminho = (tmp_path / "estoque.db").as_posix()
    engine = create_engine(
        f"sqlite:///{caminho}",
        connect_args={"check_same_thread": False},
    )

    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))

    try:
        with TestClient(main.app) as cliente:
            autenticar(cliente)  # rotas de produtos exigem login
            yield cliente
    finally:
        engine.dispose()


def cadastrar(client, nome="Caneta azul", preco=2.50, quantidade=10, descricao="Material escolar"):
    resposta = client.post("/produtos", json={
        "nome": nome,
        "descricao": descricao,
        "preco": preco,
        "quantidade": quantidade,
    })
    assert resposta.status_code == 201
    return resposta.json()


# ---------- Aplicação ----------

def test_health_check(client):
    resposta = client.get("/health")

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


def test_raiz_redireciona_para_interface_web(client):
    resposta = client.get("/", follow_redirects=False)

    assert resposta.status_code in (302, 307)
    assert resposta.headers["location"] == "/ui/"


# ---------- Listagem ----------

def test_listar_sem_produtos_retorna_lista_vazia(client):
    resposta = client.get("/produtos")

    assert resposta.status_code == 200
    assert resposta.json() == []


def test_listar_retorna_produtos_ordenados_por_id(client):
    p1 = cadastrar(client, nome="Caneta azul")
    p2 = cadastrar(client, nome="Caderno")
    p3 = cadastrar(client, nome="Borracha")

    resposta = client.get("/produtos")

    assert resposta.status_code == 200
    ids = [p["id"] for p in resposta.json()]
    assert ids == [p1["id"], p2["id"], p3["id"]]


# ---------- Atualização (PATCH) ----------

def test_atualizar_preco_mantem_demais_campos(client):
    produto = cadastrar(client)

    resposta = client.patch(f"/produtos/{produto['id']}", json={"preco": 3.75})

    assert resposta.status_code == 200
    atualizado = resposta.json()
    assert float(atualizado["preco"]) == 3.75
    assert atualizado["nome"] == "Caneta azul"
    assert atualizado["quantidade"] == 10

    # Confirma que a alteração foi gravada no banco
    consulta = client.get(f"/produtos/{produto['id']}")
    assert float(consulta.json()["preco"]) == 3.75


def test_atualizar_produto_inexistente_retorna_404(client):
    resposta = client.patch("/produtos/999", json={"nome": "Outro"})

    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Produto não encontrado"


def test_atualizar_com_preco_negativo_retorna_422_e_nao_altera(client):
    produto = cadastrar(client)

    resposta = client.patch(f"/produtos/{produto['id']}", json={"preco": -1})

    assert resposta.status_code == 422
    consulta = client.get(f"/produtos/{produto['id']}")
    assert float(consulta.json()["preco"]) == 2.50


# ---------- Remoção (DELETE) ----------

def test_remover_produto(client):
    produto = cadastrar(client)

    resposta = client.delete(f"/produtos/{produto['id']}")

    assert resposta.status_code == 204
    assert client.get(f"/produtos/{produto['id']}").status_code == 404
    assert client.get("/produtos").json() == []


def test_remover_produto_inexistente_retorna_404(client):
    resposta = client.delete("/produtos/999")

    assert resposta.status_code == 404


def test_remover_um_produto_nao_afeta_os_outros(client):
    p1 = cadastrar(client, nome="Caneta azul")
    p2 = cadastrar(client, nome="Caderno")

    client.delete(f"/produtos/{p1['id']}")

    restantes = client.get("/produtos").json()
    assert [p["id"] for p in restantes] == [p2["id"]]


# ---------- Produto inexistente ----------

def test_consultar_produto_inexistente_retorna_404(client):
    resposta = client.get("/produtos/999")

    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Produto não encontrado"


def test_entrada_em_produto_inexistente_retorna_404(client):
    resposta = client.post("/produtos/999/entrada", json={"quantidade": 5})

    assert resposta.status_code == 404


# ---------- Validação de dados (422) ----------

@pytest.mark.parametrize("dados", [
    {"nome": "", "preco": 1.0},                    # nome vazio
    {"nome": "Lápis", "preco": -5},                # preço negativo
    {"nome": "Lápis", "preco": 1.0, "quantidade": -1},  # quantidade negativa
    {"preco": 1.0},                                # sem nome
    {"nome": "Lápis"},                             # sem preço
])
def test_cadastrar_com_dados_invalidos_retorna_422(client, dados):
    resposta = client.post("/produtos", json=dados)

    assert resposta.status_code == 422
    assert client.get("/produtos").json() == []


@pytest.mark.parametrize("quantidade", [0, -3])
def test_movimentacao_com_quantidade_invalida_retorna_422(client, quantidade):
    produto = cadastrar(client)

    entrada = client.post(f"/produtos/{produto['id']}/entrada", json={"quantidade": quantidade})
    saida = client.post(f"/produtos/{produto['id']}/saida", json={"quantidade": quantidade})

    assert entrada.status_code == 422
    assert saida.status_code == 422
    assert client.get(f"/produtos/{produto['id']}").json()["quantidade"] == 10


# ---------- Fluxo completo ----------

def test_fluxo_completo_de_movimentacoes(client):
    produto = cadastrar(client, quantidade=0)
    pid = produto["id"]

    client.post(f"/produtos/{pid}/entrada", json={"quantidade": 20})
    client.post(f"/produtos/{pid}/saida", json={"quantidade": 8})
    client.post(f"/produtos/{pid}/entrada", json={"quantidade": 3})
    resposta = client.post(f"/produtos/{pid}/saida", json={"quantidade": 15})

    # 0 + 20 - 8 + 3 - 15 = 0 (saída de todo o estoque é permitida)
    assert resposta.status_code == 200
    assert resposta.json()["quantidade"] == 0

    # Com estoque zerado, qualquer saída deve ser recusada
    recusada = client.post(f"/produtos/{pid}/saida", json={"quantidade": 1})
    assert recusada.status_code == 400
