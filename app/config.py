from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://estoque:estoque@localhost:5432/estoque"

    # Usuário criado automaticamente na inicialização (se ainda não existir)
    admin_usuario: str = "admin"
    admin_senha: str = "admin123"


settings = Settings()
