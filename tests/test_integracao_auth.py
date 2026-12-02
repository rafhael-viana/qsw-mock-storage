"""Testes de integração da autenticação e das rotas protegidas.

Requisito do trabalho: "validação de middleware de autenticação/autorização
em rotas protegidas". A requisição percorre a aplicação inteira:
rota HTTP -> dependência `exigir_usuario` -> tabela `sessoes` no SQLite
temporário. Nenhum dublê de teste é usado.

Cobertura:
- login válido e inválido
- acesso a rota protegida sem token, com token inválido e com token válido
- bloqueio de escrita sem token (nada é gravado no banco)
- logout invalidando o token
- senha armazenada com hash (nunca em texto puro)
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import database, models
from app.config import settings
import app.main as main
from tests.apoio import autenticar


@pytest.fixture
def banco(tmp_path, monkeypatch):
    """SQLite temporário, recriado a cada teste. Devolve a fábrica de sessões."""
    caminho = (tmp_path / "estoque.db").as_posix()
    engine = create_engine(f"sqlite:///{caminho}", connect_args={"check_same_thread": False})
    fabrica = sessionmaker(bind=engine)

    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", fabrica)

    try:
        yield fabrica
    finally:
        engine.dispose()


@pytest.fixture
def client(banco):
    """Cliente HTTP SEM login (cada teste decide se autentica)."""
    with TestClient(main.app) as cliente:
        yield cliente


PRODUTO = {"nome": "Caneta azul", "preco": 2.50, "quantidade": 10}


# ---------- Login ----------

def test_login_valido_retorna_token(client):
    resposta = client.post("/auth/login", json={
        "usuario": settings.admin_usuario,
        "senha": settings.admin_senha,
    })

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["usuario"] == settings.admin_usuario
    assert corpo["token_type"] == "bearer"
    assert len(corpo["access_token"]) == 64


@pytest.mark.parametrize("usuario, senha", [
    ("admin", "senha-errada"),
    ("nao-existe", "admin123"),
])
def test_login_invalido_retorna_401(client, usuario, senha):
    resposta = client.post("/auth/login", json={"usuario": usuario, "senha": senha})

    assert resposta.status_code == 401
    assert resposta.json()["detail"] == "Usuário ou senha inválidos"


def test_login_grava_sessao_no_banco(client, banco):
    token = autenticar(client)

    with banco() as db:
        sessao = db.get(models.Sessao, token)
        assert sessao is not None
        usuario = db.get(models.Usuario, sessao.usuario_id)
        assert usuario.usuario == settings.admin_usuario


def test_senha_do_usuario_padrao_e_armazenada_com_hash(client, banco):
    with banco() as db:
        usuario = db.scalar(select(models.Usuario).where(models.Usuario.usuario == settings.admin_usuario))

    assert usuario is not None
    assert settings.admin_senha not in usuario.senha_hash


# ---------- Rotas protegidas ----------

@pytest.mark.parametrize("metodo, rota, corpo", [
    ("GET", "/produtos", None),
    ("POST", "/produtos", PRODUTO),
    ("POST", "/produtos/1/entrada", {"quantidade": 1}),
    ("DELETE", "/produtos/1", None),
    ("GET", "/auth/me", None),
])
def test_rota_protegida_sem_token_retorna_401(client, metodo, rota, corpo):
    resposta = client.request(metodo, rota, json=corpo)

    assert resposta.status_code == 401
    assert resposta.json()["detail"] == "Não autenticado"
    assert resposta.headers["www-authenticate"] == "Bearer"


def test_rota_protegida_com_token_invalido_retorna_401(client):
    client.headers["Authorization"] = "Bearer token-que-nao-existe"

    resposta = client.get("/produtos")

    assert resposta.status_code == 401


def test_cadastro_sem_token_nao_grava_no_banco(client, banco):
    bloqueado = client.post("/produtos", json=PRODUTO)
    assert bloqueado.status_code == 401

    # Confere direto no banco que nada foi gravado
    with banco() as db:
        assert db.scalars(select(models.Produto)).all() == []


def test_token_valido_libera_rotas_protegidas(client):
    autenticar(client)

    criado = client.post("/produtos", json=PRODUTO)
    assert criado.status_code == 201

    lista = client.get("/produtos")
    assert lista.status_code == 200
    assert [p["nome"] for p in lista.json()] == ["Caneta azul"]

    eu = client.get("/auth/me")
    assert eu.status_code == 200
    assert eu.json()["usuario"] == settings.admin_usuario


# ---------- Logout ----------

def test_logout_invalida_o_token(client, banco):
    token = autenticar(client)
    assert client.get("/produtos").status_code == 200

    resposta = client.post("/auth/logout")
    assert resposta.status_code == 204

    # Mesmo token não funciona mais e a sessão sumiu do banco
    assert client.get("/produtos").status_code == 401
    with banco() as db:
        assert db.get(models.Sessao, token) is None


def test_rotas_publicas_continuam_acessiveis_sem_login(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ui/login.html").status_code == 200
