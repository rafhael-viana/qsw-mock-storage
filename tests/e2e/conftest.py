"""Infraestrutura dos testes E2E.

- Sobe a aplicação de verdade (uvicorn) em uma porta livre, com um banco
  SQLite temporário, uma única vez por execução.
- Antes de cada teste, limpa os produtos pela API para cada cenário começar
  do mesmo estado (evita dependência entre testes / flakiness).
- Ao final de cada teste, salva um screenshot da tela final em
  artifacts/e2e/screenshots/ como evidência de execução.
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from app.config import settings

RAIZ = Path(__file__).resolve().parents[2]
EVIDENCIAS = RAIZ / "artifacts" / "e2e" / "screenshots"


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def base_url(tmp_path_factory):
    """URL da aplicação rodando. Sobrescreve o `base_url` do pytest-playwright,
    então `page.goto("/ui/")` já usa este servidor."""
    banco = (tmp_path_factory.mktemp("e2e") / "estoque_e2e.db").as_posix()
    porta = _porta_livre()
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{banco}"}

    processo = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(porta)],
        cwd=RAIZ,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{porta}"

    try:
        for _ in range(100):  # até ~10 s
            try:
                if httpx.get(f"{url}/health").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if processo.poll() is not None:
                raise RuntimeError("O servidor da aplicação encerrou ao iniciar")
            time.sleep(0.1)
        else:
            raise RuntimeError("O servidor da aplicação não respondeu a tempo")
        yield url
    finally:
        processo.terminate()
        processo.wait(timeout=10)


@pytest.fixture(scope="session")
def api(base_url):
    """Cliente HTTP autenticado, usado só para preparar/limpar dados."""
    with httpx.Client(base_url=base_url) as cliente:
        resposta = cliente.post("/auth/login", json={
            "usuario": settings.admin_usuario,
            "senha": settings.admin_senha,
        })
        resposta.raise_for_status()
        cliente.headers["Authorization"] = f"Bearer {resposta.json()['access_token']}"
        yield cliente


@pytest.fixture(autouse=True)
def banco_limpo(api):
    for produto in api.get("/produtos").json():
        api.delete(f"/produtos/{produto['id']}")


@pytest.fixture
def evidencia(page, request):
    """Screenshot da tela final de cada cenário (passando ou não)."""
    yield
    EVIDENCIAS.mkdir(parents=True, exist_ok=True)
    nome = request.node.name.replace("[", "_").replace("]", "")
    page.screenshot(path=str(EVIDENCIAS / f"{nome}.png"), full_page=True)
