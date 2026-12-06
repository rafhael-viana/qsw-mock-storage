# Estoque — Pirâmide de Testes

Trabalho final da disciplina **Testes e Qualidade de Software**.

## 1. Identificação da Equipe

| Nome completo | Matrícula |
|---------------|-----------|
| Ademar Rafhael Oliveira Viana   | PI23200381 |
| Anderson de Moura Lima   | PI23200006 |
| Allyson Juan De Sousa   | PI23200176 |
| Taylon Anderson da Silva Lima   | PI23200319 |
| Hemerson Kawan Ramos Cunha   | PI23200563 |
| Arielly Borges Araujo   | PI23100603 |
| Gabriel José Lopes Alves   | PI23200367 |
| Hemelly karine de O. Serejo   | PI23100725 |

## 2. Descrição do Sistema

Sistema web de controle de estoque (FastAPI + SQLAlchemy + HTML/JS), com persistência em SQLite (local/testes) ou PostgreSQL (Docker).

Módulos:

- **Autenticação** — login com usuário e senha (senha guardada com hash PBKDF2), token de acesso gravado no banco, logout. Todas as rotas de produtos exigem login.
- **Catálogo de produtos** — cadastro, listagem, edição e remoção.
- **Movimentação de estoque** — entradas e saídas, com bloqueio de saída maior que o estoque.

Telas (`/ui/`): Login ⇒ Produtos ⇒ Novo produto / Movimentar estoque.

Usuário padrão (criado automaticamente na primeira execução): **admin / admin123** (configurável por `ADMIN_USUARIO` e `ADMIN_SENHA`).

### Endpoints

| Método | Rota                     | Login? | Descrição          |
|--------|--------------------------|--------|--------------------|
| GET    | `/health`                | não    | Health check       |
| POST   | `/auth/login`            | não    | Login (gera token) |
| GET    | `/auth/me`               | sim    | Usuário logado     |
| POST   | `/auth/logout`           | sim    | Encerra o token    |
| GET    | `/produtos`              | sim    | Lista produtos     |
| GET    | `/produtos/{id}`         | sim    | Detalha produto    |
| POST   | `/produtos`              | sim    | Cria produto       |
| PATCH  | `/produtos/{id}`         | sim    | Atualiza produto   |
| DELETE | `/produtos/{id}`         | sim    | Remove produto     |
| POST   | `/produtos/{id}/entrada` | sim    | Entrada no estoque |
| POST   | `/produtos/{id}/saida`   | sim    | Saída do estoque   |

## 3. Mapeamento da Suíte de Testes

| Nível | Arquivo de teste | O que está sendo validado | Dublê / Ferramenta |
|-------|------------------|---------------------------|--------------------|
| Unitário | `tests/unit/test_movimentacao.py` | Regras de entrada/saída: estoque insuficiente, valor-limite, produto inexistente, persistência só em caso de sucesso | Stub (`db.get`) + Mock/Spy (`commit`, `refresh`) — `unittest.mock` |
| Unitário | `tests/unit/test_produtos_crud.py` | CRUD de produtos isolado do banco | Fake (`FakeSession` em memória) + Stub/Mock |
| Unitário | `tests/test_movimentacoes.py` | Saldo após movimentações consecutivas | Stub + Mock |
| Integração | `tests/test_integracao.py` | Rotas de cadastro, consulta, entrada e saída gravando e lendo do SQLite real | pytest + `TestClient` + SQLite temporário |
| Integração | `tests/test_integracao_crud.py` | Listagem, PATCH, DELETE, 404, 422 e fluxo completo de movimentações | pytest + `TestClient` + SQLite temporário |
| Integração | `tests/test_integracao_auth.py` | Middleware de autenticação: login válido/inválido, 401 sem token ou com token inválido, nada gravado sem login, logout invalida o token, senha salva com hash | pytest + `TestClient` + SQLite temporário |
| E2E | `tests/e2e/test_fluxos_e2e.py` | **Caminho crítico** (login ⇒ lista ⇒ cadastro ⇒ saída de estoque ⇒ mensagem e estoque na tela), senha errada, acesso sem login bloqueado, cadastro inválido, estoque insuficiente, logout | Playwright (Chromium) + pytest-playwright |

Evidências do E2E ficam em `artifacts/e2e/`:

- `artifacts/e2e/screenshots/` — tela final de **todos** os cenários;
- `artifacts/e2e/<teste>/` — **vídeo** (`video.webm`) e screenshot de cada teste que **falhar**.

## 4. Instalação e Execução

### Pré-requisitos

- Python 3.12 ou superior
- (Opcional) Docker, para rodar com PostgreSQL

### Instalar dependências

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium   # navegador usado no E2E
```

### Iniciar a aplicação (SQLite, sem Docker)

```bash
# Linux/macOS
DATABASE_URL=sqlite:///./estoque.db uvicorn app.main:app --reload
# Windows: basta dar dois cliques em rodar.bat
```

Acesse http://localhost:8000 e entre com **admin / admin123**. Documentação da API: http://localhost:8000/docs.

Com Docker (PostgreSQL): `docker compose up --build`.

### Rodar os testes

Os testes não precisam de banco instalado: cada nível cria o próprio SQLite temporário.

```bash
pytest                      # suíte completa (unitário + integração + E2E)

pytest tests/unit tests/test_movimentacoes.py   # só unitários
pytest tests/test_integracao*.py                 # só integração
pytest -m e2e                                    # só E2E (sobe o servidor sozinho)
pytest -m e2e --headed                           # E2E com o navegador visível
```
