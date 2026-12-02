from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth, models, schemas
from app.database import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=schemas.LoginSaida)
def login(dados: schemas.LoginEntrada, db: Session = Depends(get_db)):
    usuario = db.scalar(select(models.Usuario).where(models.Usuario.usuario == dados.usuario))
    if usuario is None or not auth.verificar_senha(dados.senha, usuario.senha_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário ou senha inválidos")

    token = auth.gerar_token()
    db.add(models.Sessao(token=token, usuario_id=usuario.id))
    db.commit()
    return schemas.LoginSaida(access_token=token, usuario=usuario.usuario)


@router.get("/me", response_model=schemas.UsuarioOut)
def me(usuario: models.Usuario = Depends(auth.exigir_usuario)):
    return usuario


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    _usuario: models.Usuario = Depends(auth.exigir_usuario),
    db: Session = Depends(get_db),
):
    sessao = db.get(models.Sessao, auth.extrair_token(request))
    db.delete(sessao)
    db.commit()
