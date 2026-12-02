"""Funções de apoio compartilhadas pelos testes de integração."""

from app.config import settings


def autenticar(cliente, usuario=None, senha=None):
    """Faz login pela API e passa a enviar o token em todas as requisições do cliente."""
    resposta = cliente.post("/auth/login", json={
        "usuario": usuario or settings.admin_usuario,
        "senha": senha or settings.admin_senha,
    })
    assert resposta.status_code == 200, resposta.text
    token = resposta.json()["access_token"]
    cliente.headers["Authorization"] = f"Bearer {token}"
    return token
