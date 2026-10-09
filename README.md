# Gestão de Periféricos

Sistema interno de provisionamento de equipamentos de TI para novos funcionários da **TechCorp**. Automatiza a leitura de e-mails de admissão, cruzamento com cargos e kits cadastrados, e envio de solicitações para aprovação.

## Funcionalidades

- **Importação automática** — conexão via IMAP ao Gmail corporativo para capturar e-mails de admissão
- **Parse de tabelas HTML** — extração estruturada de nome, matrícula, cargo, centro de custo e projeto
- **Cruzamento inteligente** — associação automática entre cargo importado e kit de periféricos + perfil de notebook cadastrados
- **CRUD de Cargos e Kits** — cadastro, edição, exclusão e consulta de cargos e seus kits padrão
- **Kanban de fluxo** — quadro com 4 colunas (Triagem, Documento Criado, Espera, Concluído) para acompanhamento de solicitações com drag-and-drop
- **Notificação por e-mail** — envio de solicitação para aprovadores com link de aprovação one-click
- **Pesquisa de cargos** — busca textual com filtros por cargo, kit e perfil de notebook
- **Autenticação por sessão** — login via cookie HttpOnly

## Tecnologias

### Back-end
| Tecnologia | Função |
|---|---|
| Python 3.14+ | Runtime |
| FastAPI | Framework web (API REST) |
| Uvicorn | Servidor ASGI |
| psycopg2-binary | Conexão com PostgreSQL |
| BeautifulSoup4 | Parse de HTML de e-mails |
| python-dotenv | Configuração via .env |
| Pydantic | Validação de dados |

### Front-end
| Tecnologia | Função |
|---|---|
| HTML5 | Estrutura das páginas |
| CSS3 | Estilização (tema escuro) |
| JavaScript (Vanilla) | Lógica, Fetch API, DOM, autenticação |

### Banco de Dados
| Tecnologia | Função |
|---|---|
| PostgreSQL | Banco relacional |

## Fluxo do Processo

```
Gmail (e-mail de admissão)
  → GET /buscar_admissao (IMAP + BeautifulSoup)
    → PostgreSQL (cruzamento cargo → kit)
      → Web UI (index.html)
        → Usuário revisa e confirma
          → POST /criar_solicitacoes (cria cards no Kanban)
            → POST /solicitar (envia e-mail ao aprovador)
              → Aprovador clica no link → GET /confirmar
                → Card avança no Kanban (Triagem → Documento Criado → Espera → Concluído)
```

## Estrutura do Projeto

```
.
├── Back-end/
│   └── main.py                        # Aplicação FastAPI (toda a lógica em um arquivo)
├── Front-end/
│   ├── index.html                     # Página principal — importação e solicitação
│   ├── gestao-assinatura.html         # Kanban de fluxo de assinatura
│   ├── cargos.html                    # Dashboard de cargos e kits
│   ├── cargo-form.html                # Formulário de cadastro/edição de cargo
│   ├── kits.html                      # Gerenciamento de kits de periféricos
│   ├── Tela-Pesquisa.html             # Pesquisa de cargos com filtros
│   ├── auth.js                        # Lógica de autenticação (login modal, sessão)
│   ├── script.js                      # Lógica principal (importação, Kanban)
│   └── css/
│       ├── base.css                   # Estilos globais (navbar, botões, tabelas)
│       ├── cargos.css                 # Estilos das páginas de cargos/kits
│       └── kanban.css                 # Estilos do Kanban
├── 
│   ├── comandos.txt                   # Comandos rápidos de setup (Ubuntu)
│   ├── Esboço Fluxo.png               # Diagrama de fluxo do processo
│   ├── Ficha TI.docx                  # Formulário de TI
│   ├── Itens periféricos - T.I Comparativo.xlsx
│   ├── planilha_perifericos.xlsx
│   └── relação cargos pessoas.xlsx
├── .env                               # Variáveis de ambiente (git-ignorado)
├── .env.example                       # Template de variáveis de ambiente
├── .gitignore
├── requirements.txt                   # Dependências Python
└── README.md
```

## Banco de Dados

### Tabelas

| Tabela | Descrição |
|---|---|
| `kits` | Kits de periféricos (nome + lista de itens) |
| `cargos` | Cargos com kit associado, perfil de notebook e modelos sugeridos |
| `solicitacoes` | Solicitações com nome, matrícula, cargo, centro de custo, projeto, kit e status |

### Estados do Kanban (`solicitacoes.status`)

| Status | Descrição |
|---|---|
| `Triagem` | Aguardando análise inicial |
| `Documento Criado` | Documento gerado |
| `Espera` | Aguardando ação |
| `Concluido` | Processo finalizado |

## Pré-requisitos

- Python 3.14+
- PostgreSQL
- Node.js (para live-server)
- Acesso ao Gmail corporativo com senha de app

## Setup

### 1. Clonar o repositório

```bash
git clone <url-do-repositorio>
cd gestao-de-perifericos
```

### 2. Configurar ambiente Python

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

> O repositório contém planilhas em `` com dados de referência para popular as tabelas.

Conecte ao PostgreSQL e execute os comandos para criar as tabelas:

```sql
CREATE TABLE kits (
    id SERIAL PRIMARY KEY,
    nome VARCHAR NOT NULL UNIQUE,
    itens TEXT
);

CREATE TABLE cargos (
    id SERIAL PRIMARY KEY,
    nome VARCHAR NOT NULL UNIQUE,
    kit_id INTEGER REFERENCES kits(id),
    perfil_notebook VARCHAR,
    modelos_sugeridos VARCHAR
);

CREATE TABLE solicitacoes (
    id SERIAL PRIMARY KEY,
    nome VARCHAR,
    matricula VARCHAR,
    cargo VARCHAR,
    centro_custo VARCHAR,
    projeto VARCHAR,
    kit_perifericos VARCHAR,
    status VARCHAR DEFAULT 'Triagem',
    ativo INTEGER DEFAULT 1
);
```

Copie o template e preencha com seus dados:

**Linux / macOS**
```bash
cp .env.example .env
```

**Windows (cmd)**
```cmd
copy .env.example .env
```

**Windows (PowerShell)**
```powershell
Copy-Item .env.example .env
```

```env
# E-mail (SMTP/IMAP)
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=465
IMAP_SERVER=imap.gmail.com
EMAIL_REMETENTE=seu-email@empresa.com
EMAIL_SENHA_APP=sua-senha-de-app
EMAIL_APROVADORES=aprovador1@empresa.com,aprovador2@empresa.com
EMAIL_BUSCA_TERMO=ADMISS
EMAIL_BUSCA_LIMITE=100

# Banco de Dados
DB_HOST=localhost
DB_PORT=5432
DB_USER=gestao_perifericos_app
DB_PASSWORD=troque-esta-senha
DB_NAME=gestao_perifericos

# Segurança
ADMIN_USER=admin
ADMIN_PASSWORD=troque-esta-senha
CORS_ORIGINS=http://localhost:8080,http://127.0.0.1:8080

# Opcional
URL_BASE=http://localhost:8000
LOG_LEVEL=INFO
```

> **Senha de app**: deve ser uma senha de app do Gmail (não a senha da conta).  
> **ADMIN_PASSWORD**: use uma senha forte. Não reutilize senhas pessoais ou corporativas.

### 4. Configurar ambiente Python

#### Linux / macOS

```bash
python3 -m venv Back-end/venv
source Back-end/venv/bin/activate
pip install -r requirements.txt
```

#### Windows (cmd)

```cmd
python -m venv Back-end\venv
Back-end\venv\Scripts\activate
pip install -r requirements.txt
```

#### Windows (PowerShell)

```powershell
python -m venv Back-end\venv
Back-end\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> Se o PowerShell bloquear a execução, execute `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` uma vez.

### 5. Instalar live-server (uma vez)

```bash
npm install -g live-server
```

Ou use sem instalação com `npx` (já incluso no Node.js).

---

## Executar

Você precisa de **dois terminais** rodando em paralelo.

### Terminal 1 — Back-end (FastAPI)

#### Linux / macOS

```bash
source venv/bin/activate
uvicorn Back-end.main:app --reload
```

#### Windows (cmd)

```cmd
Back-end\venv\Scripts\activate
cd Back-end
uvicorn main:app --reload
```

#### Windows (PowerShell)

```powershell
Back-end\venv\Scripts\Activate.ps1
cd Back-end
uvicorn main:app --reload
```

A API fica disponível em `http://localhost:8000`.

### Terminal 2 — Front-end (live-server)

### Autenticação por sessão
As rotas `/buscar_admissao`, `/cargos`, `/kits`, `/solicitar`, `/logout` e `/me` exigem login com `ADMIN_USER` e `ADMIN_PASSWORD`. A sessão é mantida em cookie `HttpOnly` com `SameSite=Lax`.  
As rotas de solicitações (`/criar_solicitacoes`, `/listar_solicitacoes`, `/atualizar_status_solicitacao`, `/deletar_solicitacao/{id}`) e `/confirmar` são públicas (acessíveis sem autenticação).

```bash
npx live-server Front-end
```

> No Windows, se o `npx` não for reconhecido, instale o live-server globalmente com `npm install -g live-server` e execute `live-server Front-end`.

## Endpoints da API

| Método | Rota | Autenticação | Descrição |
|---|---|---|---|
| `/login` | POST | Pública | Cria sessão autenticada |
| `/logout` | POST | Sessão | Encerra sessão autenticada |
| `/me` | GET | Sessão | Verifica sessão atual |
| `/buscar_admissao` | GET | Sessão | Busca e-mail de admissão mais recente, extrai dados e cruza com kits |
| `/solicitar` | POST | Sessão | Envia solicitação de periféricos por e-mail para aprovação |
| `/confirmar` | GET | Pública | Link de aprovação (one-click) enviado no e-mail |
| `/kits` | GET | Sessão | Retorna kits disponíveis para cadastro de cargos |
| `/kits` | POST | Sessão | Cria um kit |
| `/kits/{id}` | PUT | Sessão | Atualiza um kit |
| `/kits/{id}` | DELETE | Sessão | Exclui um kit (protegido se em uso) |
| `/cargos` | GET | Sessão | Retorna todos os cargos com seus respectivos kits e modelos de notebook |
| `/cargos` | POST | Sessão | Cria um cargo |
| `/cargos/{id}` | PUT | Sessão | Atualiza um cargo |
| `/cargos/{id}` | DELETE | Sessão | Exclui um cargo |
| `/criar_solicitacoes` | POST | Pública | Cria cards de solicitação no banco |
| `/listar_solicitacoes` | GET | Pública | Lista solicitações ativas |
| `/atualizar_status_solicitacao` | PUT | Pública | Atualiza status (drag-and-drop Kanban) |
| `/deletar_solicitacao/{id}` | DELETE | Pública | Soft-delete de solicitação |

## Endpoints Públicos

Os seguintes endpoints **não exigem autenticação** e são usados pelo Kanban e pelo link de aprovação no e-mail:

- `POST /criar_solicitacoes` — criar cards no Kanban
- `GET /listar_solicitacoes` — listar solicitações ativas
- `PUT /atualizar_status_solicitacao` — atualizar status (drag-and-drop)
- `DELETE /deletar_solicitacao/{id}` — soft-delete
- `GET /confirmar` — link de aprovação (one-click)

## Segurança

```
.
├── Back-end/
│   └── main.py                     # Aplicação FastAPI (18 endpoints)
├── Front-end/
│   ├── index.html                  # Página principal (importação + solicitação)
│   ├── gestao-assinatura.html      # Kanban de fluxo de assinatura
│   ├── cargos.html                 # Painel de manutenção de cargos e kits
│   ├── cargo-form.html             # Formulário de cadastro/edição de cargos
│   ├── kits.html                   # Gerenciamento de kits de periféricos
│   ├── Tela-Pesquisa.html          # Consulta e busca de cargos/kits
│   ├── auth.js                     # Autenticação via cookie HttpOnly (authFetch)
│   ├── script.js                   # Lógica da página de admissões (index.html)
│   ├── css/
│   │   ├── base.css                # Estilos compartilhados (navbar, botões, tabelas)
│   │   ├── cargos.css              # Estilos das páginas de cargos/kits/pesquisa
│   │   └── kanban.css              # Estilos do kanban + modal de detalhes
│   └── ...
├── 
│   ├── comandos.txt                # Instruções de setup
│   ├── Esboço Fluxo.png            # Fluxo do processo
│   └── ...planilhas...
├── .env                            # Variáveis de ambiente (não versionado)
├── .env.example                    # Template do .env
├── .gitignore
├── requirements.txt
└── README.md
```

## Licença

Uso interno — TechCorp.



