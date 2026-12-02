
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import database
import app.main as main
from tests.apoio import autenticar

@pytest.fixture
def client(tmp_path, monkeypatch):
    # Cria um banco de dados temporario para os testes
    caminho = (tmp_path / "estoque.db").as_posix()

    engine = create_engine(
        f"sqlite:///{caminho}",
        connect_args={"check_same_thread": False}
    )

    # Configura a aplicacao para usar o banco de teste
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(
        database, "SessionLocal",
        sessionmaker(bind=engine)
    )

    try:
        with TestClient(main.app) as cliente:
            autenticar(cliente)  # rotas de produtos exigem login
            yield cliente
    finally:
        engine.dispose()

def cadastrar_produto(client):
    resposta = client.post("/produtos", json={
        "nome": "Caneta azul",
        "descricao": "Material escolar",
        "preco": 2.50,
        "quantidade": 10
    })

    assert resposta.status_code == 201
    return resposta.json()

# Teste 1: cadastro de produto
def test_cadastrar_produto(client):
    produto = cadastrar_produto(client)

    assert produto["nome"] == "Caneta azul"
    assert produto["quantidade"] == 10
    assert produto["id"] is not None

    consulta = client.get(f"/produtos/{produto['id']}")
    assert consulta.status_code == 200
    assert consulta.json()["nome"] == "Caneta azul"

# Teste 2: consulta de produto cadastrado
def test_consultar_produto(client):
    produto = cadastrar_produto(client)

    resposta = client.get(f"/produtos/{produto['id']}")

    assert resposta.status_code == 200
    assert resposta.json() == produto

# Teste 3: entrada de estoque
def test_entrada_estoque(client):
    produto = cadastrar_produto(client)
    produto_id = produto["id"]

    resposta = client.post(
        f"/produtos/{produto_id}/entrada",
        json={"quantidade": 5}
    )

    assert resposta.status_code == 200
    assert resposta.json()["quantidade"] == 15

    consulta = client.get(f"/produtos/{produto_id}")
    assert consulta.json()["quantidade"] == 15

# Teste 4: saida de estoque
def test_saida_estoque(client):
    produto = cadastrar_produto(client)
    produto_id = produto["id"]

    resposta = client.post(
        f"/produtos/{produto_id}/saida",
        json={"quantidade": 3}
    )

    assert resposta.status_code == 200
    assert resposta.json()["quantidade"] == 7

    consulta = client.get(f"/produtos/{produto_id}")
    assert consulta.json()["quantidade"] == 7

# Teste 5: saida com estoque insuficiente
def test_estoque_insuficiente(client):
    produto = cadastrar_produto(client)
    produto_id = produto["id"]

    resposta = client.post(
        f"/produtos/{produto_id}/saida",
        json={"quantidade": 20}
    )

    assert resposta.status_code == 400
    assert resposta.json()["detail"] == "Estoque insuficiente"

    consulta = client.get(f"/produtos/{produto_id}")
    assert consulta.json()["quantidade"] == 10