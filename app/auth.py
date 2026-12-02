"""Autenticação: hash de senha, emissão de token e proteção de rotas.

Fluxo:
1. POST /auth/login confere usuário e senha e grava um token na tabela `sessoes`.
2. O cliente envia o token no cabeçalho `Authorization: Bearer <token>`.
3. A dependência `exigir_usuario` valida o token em toda rota protegida
   e responde 401 quando ele está ausente, inválido ou já encerrado (logout).
"""

import hashlib
import hmac
import secrets

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.database import get_db

_ITERACOES = 100_000


def gerar_hash_senha(senha: str) -> str:
    sal = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), _ITERACOES)
    return f"{sal}${digest.hex()}"


def verificar_senha(senha: str, senha_hash: str) -> bool:
    try:
        sal, esperado = senha_hash.split("$", 1)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), _ITERACOES)
    return hmac.compare_digest(digest.hex(), esperado)


def gerar_token() -> str:
    return secrets.token_hex(32)


def criar_usuario_padrao(db: Session) -> None:
    """Cria o usuário administrador configurado em .env, se ainda não existir."""
    existe = db.scalar(select(models.Usuario).where(models.Usuario.usuario == settings.admin_usuario))
    if existe is None:
        db.add(models.Usuario(usuario=settings.admin_usuario, senha_hash=gerar_hash_senha(settings.admin_senha)))
        db.commit()


def _nao_autorizado() -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Não autenticado",
        headers={"WWW-Authenticate": "Bearer"},
    )


def extrair_token(request: Request) -> str:
    cabecalho = request.headers.get("Authorization", "")
    esquema, _, token = cabecalho.partition(" ")
    if esquema.lower() != "bearer" or not token:
        raise _nao_autorizado()
    return token


def exigir_usuario(request: Request, db: Session = Depends(get_db)) -> models.Usuario:
    """Dependência usada para proteger rotas: devolve o usuário logado ou 401."""
    token = extrair_token(request)
    sessao = db.get(models.Sessao, token)
    if sessao is None:
        raise _nao_autorizado()
    return db.get(models.Usuario, sessao.usuario_id)
