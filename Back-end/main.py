import email
import html
import imaplib
import json
import logging
import os
import secrets
import smtplib
import traceback
import unicodedata
import urllib.parse
import psycopg2
from email.header import decode_header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Optional
import psycopg2
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from fastapi import BackgroundTasks, Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("gestao_perifericos")

app = FastAPI()

CORS_ORIGINS = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:8080,http://127.0.0.1:8080",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip() for origin in CORS_ORIGINS.split(",") if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)

# --- CONFIGURAÇÕES ---
ADMIN_USER = os.getenv("ADMIN_USER")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
SESSION_COOKIE = "gestao_perifericos_session"
SESSIONS = set()

IMAP_SERVER = os.getenv("IMAP_SERVER", "imap.gmail.com")
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
EMAIL_REMETENTE = os.getenv("EMAIL_REMETENTE")
EMAIL_SENHA = os.getenv("EMAIL_SENHA_APP")
EMAIL_APROVADORES = [
    email.strip()
    for email in os.getenv("EMAIL_APROVADORES", "").split(",")
    if email.strip()
]
EMAIL_BUSCA_TERMO = os.getenv("EMAIL_BUSCA_TERMO", "ADMISS")
EMAIL_BUSCA_LIMITE = int(os.getenv("EMAIL_BUSCA_LIMITE", "100"))
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
URL_BASE = os.getenv("URL_BASE", "http://localhost:8000")
DADOS_CONEXAO = (
    f"host={DB_HOST} "
    f"port={DB_PORT} "
    f"dbname={DB_NAME} "
    f"user={DB_USER} "
    f"password={DB_PASSWORD}"
)


if not ADMIN_USER or not ADMIN_PASSWORD:
    raise RuntimeError("ADMIN_USER e ADMIN_PASSWORD devem estar configurados no .env")

if not DB_NAME or not DB_USER or not DB_PASSWORD:
    raise RuntimeError(
        "DB_NAME, DB_USER e DB_PASSWORD devem estar configurados no .env"
    )


class LoginRequest(BaseModel):
    usuario: str
    senha: str


class Solicitacao(BaseModel):
    matricula: str
    colaborador: str
    cargo: str
    lista_perifericos: str
    perfil_notebook: str = ""
    modelos_sugeridos: str = ""


class CargoPayload(BaseModel):
    nome: str
    kit_id: int
    perfil_notebook: str = ""
    modelos_sugeridos: str = ""


class KitPayload(BaseModel):
    nome: str
    itens: str
    valor: float = 0.0


class CardSolicitacao(BaseModel):
    nome: str
    matricula: str
    cargo: str
    c_custo: str
    projeto: str
    kit_perifericos: str


class ListaSolicitacoes(BaseModel):
    solicitacoes: List[CardSolicitacao]


class AtualizarStatus(BaseModel):
    id: int
    novo_status: str


async def verificar_sessao(
    gestao_perifericos_session: Optional[str] = Cookie(default=None),
):
    if not gestao_perifericos_session or gestao_perifericos_session not in SESSIONS:
        raise HTTPException(status_code=401, detail="Autenticação necessária.")


# --- UTILITÁRIOS ---


def remover_acentos(texto):
    if not texto:
        return ""
    texto_sem_acento = (
        unicodedata.normalize("NFKD", texto).encode("ASCII", "ignore").decode("utf-8")
    )
    return texto_sem_acento.upper().strip()


def limpar_campo(elemento):
    if elemento is None:
        return ""
    try:
        texto = getattr(elemento, "text", str(elemento))
        if texto is None:
            return ""
        texto_str = str(texto)
        return " ".join(texto_str.replace("\xa0", " ").split())
    except Exception:
        return ""


def decodificar_assunto(valor):
    if not valor:
        return ""
    partes = []
    for parte, encoding in decode_header(valor):
        if isinstance(parte, bytes):
            partes.append(parte.decode(encoding or "utf-8", errors="ignore"))
        else:
            partes.append(parte)
    return "".join(partes)


def texto_normalizado(texto):
    return remover_acentos(texto).replace(" ", "")


def extrair_html_email(msg):
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True)
                return payload.decode(errors="ignore") if payload else ""
    payload = msg.get_payload(decode=True)
    return payload.decode(errors="ignore") if payload else ""


def encontrar_tabela_admissao(soup):
    melhor_tabela = None
    maior_quantidade_linhas_validas = 0
    for tabela in soup.find_all("table"):
        linhas_validas = 0
        for row in tabela.find_all("tr"):
            if len(row.find_all("td")) >= 6:
                linhas_validas += 1
        if linhas_validas > maior_quantidade_linhas_validas:
            melhor_tabela = tabela
            maior_quantidade_linhas_validas = linhas_validas
    return melhor_tabela


def processar_tabela_admissao(tabela):
    linhas = tabela.find_all("tr")[1:]
    with obter_conexao() as conexao:
        with conexao.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT c.nome, c.perfil_notebook, c.modelos_sugeridos, k.itens
                FROM cargos c
                LEFT JOIN kits k ON c.kit_id = k.id
                """
            )
            banco_kits = cursor.fetchall()

    lista_colaboradores = []
    for row in linhas:
        colunas = row.find_all("td")
        if len(colunas) < 6:
            continue
        cargo_original = limpar_campo(colunas[5].text)
        cargo_limpo = remover_acentos(cargo_original)
        kit_achado = ""
        perfil_notebook = ""
        modelos_sugeridos = ""
        for item_bd in banco_kits:
            bd_nome_limpo = remover_acentos(item_bd["nome"])
            if cargo_limpo in bd_nome_limpo or bd_nome_limpo in cargo_limpo:
                kit_achado = item_bd["itens"] or ""
                perfil_notebook = item_bd["perfil_notebook"] or ""
                modelos_sugeridos = item_bd["modelos_sugeridos"] or ""
                break
        lista_colaboradores.append(
            {
                "funcionario": limpar_campo(colunas[0].text),
                "cc": limpar_campo(colunas[1].text),
                "matricula": limpar_campo(colunas[2].text),
                "projeto": limpar_campo(colunas[3].text),
                "cargo": cargo_original,
                "itens_perifericos": kit_achado,
                "perfil_notebook": perfil_notebook,
                "modelos_sugeridos": modelos_sugeridos,
            }
        )
    return lista_colaboradores


def obter_conexao():
    return psycopg2.connect(DADOS_CONEXAO)


def registrar_auditoria(cursor, tabela, registro_id, acao, dados_antes=None, dados_depois=None, usuario="admin"):
    # O PostgreSQL espera texto/JSON: serializa os dicionários (Decimal vira string)
    dados_antes = json.dumps(dados_antes, ensure_ascii=False, default=str) if dados_antes is not None else None
    dados_depois = json.dumps(dados_depois, ensure_ascii=False, default=str) if dados_depois is not None else None
    cursor.execute(
        """
        INSERT INTO auditoria (tabela, registro_id, acao, dados_antes, dados_depois, usuario)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (tabela, registro_id, acao, dados_antes, dados_depois, usuario),
    )


def enviar_email_confirmacao(dados: Solicitacao):
    if not EMAIL_REMETENTE or not EMAIL_SENHA or not EMAIL_APROVADORES:
        logger.error("Configuração de e-mail incompleta no .env")
        return

    colaborador = html.escape(dados.colaborador)
    cargo = html.escape(dados.cargo)
    perfil_notebook = html.escape(dados.perfil_notebook)
    modelos_sugeridos = html.escape(dados.modelos_sugeridos)
    lista_perifericos = html.escape(dados.lista_perifericos)
    colaborador_url = urllib.parse.quote(dados.colaborador)

    msg = MIMEMultipart()
    msg["From"] = EMAIL_REMETENTE
    msg["To"] = ", ".join(EMAIL_APROVADORES)
    msg["Subject"] = f"SOLICITAÇÃO DE PERIFÉRICOS: {dados.colaborador}"

    corpo = f"""
        <!DOCTYPE html>
        <html lang="pt-BR">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
        </head>
        <body style="margin: 0; padding: 0; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f4f4f5; color: #333333;">
            <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color: #f4f4f5; padding: 20px;">
                <tr>
                    <td align="center">
                        <table width="600" cellpadding="0" cellspacing="0" border="0" style="background-color: #ffffff; border-radius: 8px; overflow: hidden; border: 1px solid #e4e4e7;">
                            <tr>
                                <td style="background-color: #2563eb; padding: 20px; text-align: center;">
                                    <h2 style="color: #ffffff; margin: 0; font-size: 22px;">Nova Solicitação de Equipamentos</h2>
                                    <p style="color: #bfdbfe; margin: 5px 0 0 0; font-size: 14px;">Processo de Admissão - TechCorp</p>
                                </td>
                            </tr>
                            <tr>
                                <td style="padding: 30px;">
                                    <p style="margin-top: 0; font-size: 16px;">Olá, equipe.</p>
                                    <p style="font-size: 16px; margin-bottom: 25px; color: #475569;">Uma nova solicitação de periféricos e notebook foi gerada. Confira os detalhes abaixo:</p>

                                    <table width="100%" cellpadding="12" cellspacing="0" border="0" style="background-color: #f8fafc; border-radius: 6px; border: 1px solid #e2e8f0; margin-bottom: 30px;">
                                        <tr><td style="border-bottom: 1px solid #e2e8f0; font-size: 14px;"><strong>Colaborador:</strong> {colaborador}</td></tr>
                                        <tr><td style="border-bottom: 1px solid #e2e8f0; font-size: 14px;"><strong>Matrícula:</strong> {dados.matricula}</td></tr>
                                        <tr><td style="border-bottom: 1px solid #e2e8f0; font-size: 14px;"><strong>Cargo:</strong> {cargo}</td></tr>
                                        <tr><td style="border-bottom: 1px solid #e2e8f0; font-size: 14px;"><strong>Perfil Notebook:</strong> {perfil_notebook}</td></tr>
                                        <tr><td style="border-bottom: 1px solid #e2e8f0; font-size: 14px;"><strong>Modelos Sugeridos:</strong> {modelos_sugeridos}</td></tr>
                                        <tr><td style="font-size: 14px;"><strong>Itens do Kit:</strong> {lista_perifericos}</td></tr>
                                    </table>

                                    <p style="font-size: 15px; color: #475569; text-align: center; margin-bottom: 20px;">
                                        Para aprovar a solicitação, clique no botão abaixo:
                                    </p>

                                    <table width="100%" cellpadding="0" cellspacing="0" border="0">
                                        <tr>
                                            <td align="center">
                                                <a href="{URL_BASE}/confirmar?colaborador={colaborador_url}&matricula={dados.matricula}"
                                                   style="background-color: #2563eb; color: #ffffff; padding: 14px 28px; text-decoration: none; border-radius: 6px; font-weight: bold; font-size: 16px; display: inline-block; border: 1px solid #1d4ed8;">
                                                   Aprovar Solicitação
                                                </a>
                                            </td>
                                        </tr>
                                    </table>
                                </td>
                            </tr>
                            <tr>
                                <td style="background-color: #f1f5f9; padding: 15px; text-align: center; border-top: 1px solid #e2e8f0;">
                                    <p style="color: #64748b; font-size: 12px; margin: 0;">Este é um e-mail automático gerado pelo sistema interno. Por favor, não responda.</p>
                                </td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>
        </body>
        </html>
    """

    msg.attach(MIMEText(corpo, "html"))

    try:
        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT) as server:
            server.login(EMAIL_REMETENTE, EMAIL_SENHA)
            server.send_message(msg, to_addrs=EMAIL_APROVADORES)
        logger.info(
            "E-mail de confirmação enviado para %d aprovador(es)",
            len(EMAIL_APROVADORES),
        )
    except Exception:
        logger.exception("Erro ao enviar e-mail de confirmação")


@app.post("/login")
async def login(credenciais: LoginRequest, response: Response):
    usuario_valido = secrets.compare_digest(credenciais.usuario, ADMIN_USER)
    senha_valida = secrets.compare_digest(credenciais.senha, ADMIN_PASSWORD)

    if not usuario_valido or not senha_valida:
        logger.warning(
            "Tentativa de login inválida para usuário '%s'", credenciais.usuario
        )
        raise HTTPException(status_code=401, detail="Usuário ou senha inválidos.")

    token = secrets.token_urlsafe(32)
    SESSIONS.add(token)
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="none",
        secure=True,
        max_age=60 * 60 * 8,
    )
    logger.info("Login realizado para usuário '%s'", credenciais.usuario)
    return {"status": "sucesso"}


@app.post("/logout")
async def logout(
    response: Response,
    gestao_perifericos_session: Optional[str] = Cookie(default=None),
):
    if gestao_perifericos_session:
        SESSIONS.discard(gestao_perifericos_session)
    response.delete_cookie(SESSION_COOKIE)
    return {"status": "sucesso"}


@app.get("/me")
async def me(_auth=Depends(verificar_sessao)):
    return {"status": "autenticado"}


@app.post("/solicitar")
async def solicitar(
    dados: Solicitacao,
    background_tasks: BackgroundTasks,
    _auth=Depends(verificar_sessao),
):
    background_tasks.add_task(enviar_email_confirmacao, dados)
    logger.info("Solicitação recebida para matrícula %s", dados.matricula)
    return {
        "status": "sucesso",
        "mensagem": "Solicitação recebida! O e-mail de aprovação está sendo enviado.",
    }


@app.get("/confirmar")
async def confirmar_solicitacao(colaborador: str, matricula: str):
    try:
        with obter_conexao() as conexao:
            with conexao.cursor() as cursor:
                cursor.execute(
                    "UPDATE solicitacoes SET status = 'Concluido' WHERE matricula = %s AND ativo = 1",
                    (matricula,),
                )
                atualizados = cursor.rowcount

        logger.info(
            "Solicitação aprovada via link — matrícula %s, %d registro(s) atualizado(s)",
            matricula, atualizados,
        )

        if atualizados == 0:
            return Response(
                content=f"""<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="UTF-8"><title>Aprovação</title></head>
<body style="font-family:sans-serif;text-align:center;padding:60px 20px;">
    <h1 style="color:#f59e0b;">⚠️ Solicitação não encontrada</h1>
    <p>Matrícula <strong>{html.escape(matricula)}</strong> não encontrada ou já processada.</p>
</body>
</html>""",
                media_type="text/html",
            )

        return Response(
            content=f"""<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="UTF-8"><title>Aprovação</title></head>
<body style="font-family:sans-serif;text-align:center;padding:60px 20px;">
    <h1 style="color:#22c55e;">✅ Solicitação Aprovada</h1>
    <p><strong>{html.escape(colaborador)}</strong> — Matrícula {html.escape(matricula)}</p>
    <p style="color:#666;">Status atualizado para <strong>Concluído</strong>.</p>
</body>
</html>""",
            media_type="text/html",
        )
    except Exception:
        logger.exception("Erro ao aprovar solicitação")
        return Response(
            content="<html><body><h1>Erro ao processar aprovação</h1><p>Tente novamente mais tarde.</p></body></html>",
            media_type="text/html",
            status_code=500,
        )


@app.get("/cargos")
async def listar_cargos(_auth=Depends(verificar_sessao)):
    try:
        with obter_conexao() as conexao:
            with conexao.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    SELECT c.id, c.nome AS cargo_nome, c.kit_id,
                           c.perfil_notebook, c.modelos_sugeridos,
                           k.nome AS kit_nome, k.itens, k.valor
                    FROM cargos c
                    INNER JOIN kits k ON c.kit_id = k.id
                    WHERE c.ativo = TRUE AND k.ativo = TRUE
                    ORDER BY c.nome
                    """
                )
                resultados = cursor.fetchall()

        cargos_formatados = {}
        for linha in resultados:
            modelos_lista = (
                linha["modelos_sugeridos"].split(", ")
                if linha["modelos_sugeridos"]
                else []
            )
            cargos_formatados[linha["cargo_nome"]] = {
                "id": linha["id"],
                "kit_id": linha["kit_id"],
                "kit": linha["kit_nome"],
                "itens": linha["itens"],
                "valor": float(linha["valor"]) if linha["valor"] else 0,
                "perfil_notebook": linha["perfil_notebook"],
                "modelos_sugeridos": modelos_lista,
            }

        logger.info(
            "Consulta de cargos retornou %d registro(s)", len(cargos_formatados)
        )
        return cargos_formatados
    except Exception:
        logger.exception("Erro ao buscar cargos no banco de dados")
        raise HTTPException(
            status_code=500,
            detail="Erro ao buscar cargos no banco de dados.",
        )


@app.get("/kits")
async def listar_kits(_auth=Depends(verificar_sessao)):
    try:
        with obter_conexao() as conexao:
            with conexao.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute("SELECT id, nome, itens, valor FROM kits WHERE ativo = TRUE ORDER BY id")
                kits = cursor.fetchall()

        return [
            {
                "id": kit["id"],
                "nome": kit["nome"],
                "itens": kit["itens"],
                "valor": float(kit["valor"]) if kit["valor"] else 0,
            }
            for kit in kits
        ]
    except Exception:
        logger.exception("Erro ao buscar kits no banco de dados")
        raise HTTPException(
            status_code=500, detail="Erro ao buscar kits no banco de dados."
        )


@app.post("/kits")
async def criar_kit(dados: KitPayload, _auth=Depends(verificar_sessao)):
    nome = dados.nome.strip().upper()
    itens = dados.itens.strip()
    if not nome:
        raise HTTPException(status_code=422, detail="Nome do kit é obrigatório.")
    if not itens:
        raise HTTPException(status_code=422, detail="Itens do kit são obrigatórios.")
    try:
        with obter_conexao() as conexao:
            with conexao.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    INSERT INTO kits (nome, itens, valor)
                    VALUES (%s, %s, %s)
                    RETURNING id
                    """,
                    (nome, itens),
                )
                kit = cursor.fetchone()
                registrar_auditoria(cursor, "kits", kit["id"], "CRIAR",
                                    dados_depois={"nome": dados.nome, "itens": dados.itens, "valor": dados.valor})
                conexao.commit()

        logger.info("Kit criado com id %s", kit["id"])
        return {"status": "sucesso", "id": kit["id"]}
    except psycopg2.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="Já existe um kit com esse nome.")
    except Exception:
        logger.exception("Erro ao criar kit")
        raise HTTPException(status_code=500, detail="Erro ao criar kit.")


@app.put("/kits/{kit_id}")
async def atualizar_kit(
    kit_id: int, dados: KitPayload, _auth=Depends(verificar_sessao)
):
    try:
        with obter_conexao() as conexao:
            with conexao.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute("SELECT id, nome, itens, valor FROM kits WHERE id = %s", (kit_id,))
                antes = cursor.fetchone()

                cursor.execute(
                    """
                    UPDATE kits
                    SET nome = %s,
                        itens = %s,
                        valor = %s
                    WHERE id = %s
                    """,
                    (dados.nome.strip().upper(), dados.itens.strip(), dados.valor, kit_id),
                )
                if cursor.rowcount == 0:
                    raise HTTPException(status_code=404, detail="Kit não encontrado.")

                dados_antes = dict(antes) if antes else None
                if dados_antes and "valor" in dados_antes:
                    dados_antes["valor"] = float(dados_antes["valor"])
                registrar_auditoria(cursor, "kits", kit_id, "ALTERAR",
                                    dados_antes=dados_antes,
                                    dados_depois={"nome": dados.nome, "itens": dados.itens, "valor": dados.valor})
                conexao.commit()

        logger.info("Kit atualizado com id %s", kit_id)
        return {"status": "sucesso"}
    except HTTPException:
        raise
    except psycopg2.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="Já existe um kit com esse nome.")
    except Exception:
        logger.exception("Erro ao atualizar kit")
        raise HTTPException(status_code=500, detail="Erro ao atualizar kit.")


@app.delete("/kits/{kit_id}")
async def excluir_kit(kit_id: int, _auth=Depends(verificar_sessao)):
    try:
        with obter_conexao() as conexao:
            with conexao.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    "SELECT COUNT(*) AS total FROM cargos WHERE kit_id = %s AND ativo = TRUE", (kit_id,)
                )
                uso = cursor.fetchone()
                if uso and uso["total"] > 0:
                    raise HTTPException(
                        status_code=409,
                        detail="Este kit está vinculado a cargos ativos. Altere os cargos antes de excluir.",
                    )

                cursor.execute("SELECT id, nome, itens, valor FROM kits WHERE id = %s", (kit_id,))
                antes = cursor.fetchone()

                cursor.execute("UPDATE kits SET ativo = FALSE WHERE id = %s", (kit_id,))
                if cursor.rowcount == 0:
                    raise HTTPException(status_code=404, detail="Kit não encontrado.")

                dados_antes = dict(antes) if antes else None
                if dados_antes and "valor" in dados_antes:
                    dados_antes["valor"] = float(dados_antes["valor"])
                registrar_auditoria(cursor, "kits", kit_id, "EXCLUIR (soft delete)", dados_antes=dados_antes)
                conexao.commit()

        logger.info("Kit desativado com id %s", kit_id)
        return {"status": "sucesso"}
    except HTTPException:
        raise
    except Exception:
        logger.exception("Erro ao excluir kit")
        raise HTTPException(status_code=500, detail="Erro ao excluir kit.")


@app.post("/cargos")
async def criar_cargo(dados: CargoPayload, _auth=Depends(verificar_sessao)):
    nome = dados.nome.strip().upper()
    if not nome:
        raise HTTPException(status_code=422, detail="Nome do cargo é obrigatório.")
    try:
        with obter_conexao() as conexao:
            with conexao.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    INSERT INTO cargos (nome, kit_id, perfil_notebook, modelos_sugeridos)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        nome,
                        dados.kit_id,
                        dados.perfil_notebook.strip(),
                        dados.modelos_sugeridos.strip(),
                    ),
                )
                cargo = cursor.fetchone()
                registrar_auditoria(cursor, "cargos", cargo["id"], "CRIAR",
                                    dados_depois={"nome": dados.nome, "kit_id": dados.kit_id,
                                                   "perfil_notebook": dados.perfil_notebook, "modelos_sugeridos": dados.modelos_sugeridos})
                conexao.commit()

        logger.info("Cargo criado com id %s", cargo["id"])
        return {"status": "sucesso", "id": cargo["id"]}
    except psycopg2.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="Já existe um cargo com esse nome.")
    except Exception:
        logger.exception("Erro ao criar cargo")
        raise HTTPException(status_code=500, detail="Erro ao criar cargo.")


@app.put("/cargos/{cargo_id}")
async def atualizar_cargo(
    cargo_id: int, dados: CargoPayload, _auth=Depends(verificar_sessao)
):
    try:
        with obter_conexao() as conexao:
            with conexao.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute("SELECT id, nome, kit_id, perfil_notebook, modelos_sugeridos FROM cargos WHERE id = %s", (cargo_id,))
                antes = cursor.fetchone()

                cursor.execute(
                    """
                    UPDATE cargos
                    SET nome = %s,
                        kit_id = %s,
                        perfil_notebook = %s,
                        modelos_sugeridos = %s
                    WHERE id = %s
                    """,
                    (
                        dados.nome.strip().upper(),
                        dados.kit_id,
                        dados.perfil_notebook.strip(),
                        dados.modelos_sugeridos.strip(),
                        cargo_id,
                    ),
                )
                if cursor.rowcount == 0:
                    raise HTTPException(status_code=404, detail="Cargo não encontrado.")

                registrar_auditoria(cursor, "cargos", cargo_id, "ALTERAR",
                                    dados_antes=dict(antes) if antes else None,
                                    dados_depois={"nome": dados.nome, "kit_id": dados.kit_id,
                                                   "perfil_notebook": dados.perfil_notebook, "modelos_sugeridos": dados.modelos_sugeridos})
                conexao.commit()

        logger.info("Cargo atualizado com id %s", cargo_id)
        return {"status": "sucesso"}
    except HTTPException:
        raise
    except psycopg2.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="Já existe um cargo com esse nome.")
    except Exception:
        logger.exception("Erro ao atualizar cargo")
        raise HTTPException(status_code=500, detail="Erro ao atualizar cargo.")


@app.delete("/cargos/{cargo_id}")
async def excluir_cargo(cargo_id: int, _auth=Depends(verificar_sessao)):
    try:
        with obter_conexao() as conexao:
            with conexao.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute("SELECT id, nome, kit_id, perfil_notebook, modelos_sugeridos FROM cargos WHERE id = %s", (cargo_id,))
                antes = cursor.fetchone()

                cursor.execute("UPDATE cargos SET ativo = FALSE WHERE id = %s", (cargo_id,))
                if cursor.rowcount == 0:
                    raise HTTPException(status_code=404, detail="Cargo não encontrado.")

                registrar_auditoria(cursor, "cargos", cargo_id, "EXCLUIR (soft delete)", dados_antes=dict(antes) if antes else None)
                conexao.commit()

        logger.info("Cargo desativado com id %s", cargo_id)
        return {"status": "sucesso"}
    except HTTPException:
        raise
    except Exception:
        logger.exception("Erro ao excluir cargo")
        raise HTTPException(status_code=500, detail="Erro ao excluir cargo.")


@app.get("/buscar_admissao")
async def buscar_dados_admissao(_auth=Depends(verificar_sessao)):
    mail = None
    try:
        mail = imaplib.IMAP4_SSL(os.getenv("IMAP_SERVER", "imap.gmail.com"))
        mail._encoding = "utf-8"
        mail.login(EMAIL_REMETENTE, EMAIL_SENHA)
        status, _ = mail.select("INBOX", readonly=True)
        if status != "OK":
            raise HTTPException(
                status_code=500, detail="Não foi possível abrir a caixa de entrada."
            )

        status, messages = mail.search(None, "ALL")
        if status != "OK":
            raise HTTPException(
                status_code=500, detail="Não foi possível pesquisar e-mails."
            )

        email_ids = messages[0].split()

        if not email_ids:
            raise HTTPException(status_code=404, detail="Caixa de entrada vazia.")

        termo_busca = texto_normalizado(EMAIL_BUSCA_TERMO)
        email_encontrado_id = None
        assuntos_verificados = []

        for email_id in reversed(email_ids[-EMAIL_BUSCA_LIMITE:]):
            status, msg_data = mail.fetch(
                email_id, "(BODY.PEEK[HEADER.FIELDS (SUBJECT)])"
            )
            if status != "OK":
                logger.warning(
                    "Falha ao buscar assunto do e-mail id %s",
                    email_id.decode(errors="ignore"),
                )
                continue

            for response_part in msg_data:
                if not isinstance(response_part, tuple):
                    continue

                msg = email.message_from_bytes(response_part[1])
                subject = decodificar_assunto(msg.get("Subject"))
                assuntos_verificados.append(subject)

                if termo_busca in texto_normalizado(subject):
                    email_encontrado_id = email_id
                    break

            if email_encontrado_id:
                break

        if not email_encontrado_id:
            logger.info(
                "Nenhum e-mail encontrado com termo '%s'. Últimos assuntos verificados: %s",
                EMAIL_BUSCA_TERMO,
                assuntos_verificados[:10],
            )
            raise HTTPException(
                status_code=404,
                detail=f"E-mail de admissão não encontrado nos últimos {EMAIL_BUSCA_LIMITE} e-mails.",
            )

        logger.info(
            "E-mail de admissão encontrado pelo termo '%s' no id %s",
            EMAIL_BUSCA_TERMO,
            email_encontrado_id.decode(errors="ignore"),
        )
        status, msg_data = mail.fetch(email_encontrado_id, "(BODY.PEEK[])")
        if status != "OK":
            raise HTTPException(
                status_code=500,
                detail="Não foi possível carregar o e-mail de admissão.",
            )
        for response_part in msg_data:
            if not isinstance(response_part, tuple):
                continue

            msg = email.message_from_bytes(response_part[1])
            html_content = extrair_html_email(msg)
            if not html_content:
                continue

            soup = BeautifulSoup(html_content, "html.parser")
            tabela = encontrar_tabela_admissao(soup)
            if not tabela:
                raise HTTPException(
                    status_code=404,
                    detail="Tabela não encontrada no e-mail.",
                )

            colaboradores = processar_tabela_admissao(tabela)
            if not colaboradores:
                raise HTTPException(
                    status_code=404,
                    detail="Tabela encontrada, mas nenhum colaborador válido foi identificado.",
                )

            logger.info(
                "E-mail de admissão processado com %d colaborador(es)",
                len(colaboradores),
            )
            return {"status": "sucesso", "dados": colaboradores}

        raise HTTPException(status_code=404, detail="Erro ao processar e-mail.")
    except HTTPException:
        raise
    except Exception:
        logger.exception("Erro ao buscar e-mail de admissão")
        raise HTTPException(
            status_code=500, detail="Erro ao buscar e-mail de admissão."
        )
    finally:
        if mail:
            try:
                mail.logout()
            except:
                pass


# --- NOVAS ROTAS DO FLUXO DE SOLICITAÇÃO ---


@app.post("/criar_solicitacoes")
async def criar_solicitacoes(dados: ListaSolicitacoes, _auth=Depends(verificar_sessao)):
    conexao = None
    try:
        conexao = obter_conexao()
        cursor = conexao.cursor()

        query = """
            INSERT INTO solicitacoes (nome, matricula, cargo, centro_custo, projeto, kit_perifericos, status, ativo)
            VALUES (%s, %s, %s, %s, %s, %s, 'Triagem', 1)
        """

        valores = [
            (s.nome, s.matricula, s.cargo, s.c_custo, s.projeto, s.kit_perifericos)
            for s in dados.solicitacoes
        ]

        cursor.executemany(query, valores)
        conexao.commit()
        cursor.close()

        return {
            "status": "sucesso",
            "mensagem": f"{len(valores)} solicitações enviadas para o fluxo!",
        }
    except Exception:
        traceback.print_exc()
        raise HTTPException(
            status_code=500, detail="Erro ao salvar solicitações no banco de dados."
        )
    finally:
        if conexao:
            conexao.close()


@app.get("/listar_solicitacoes")
async def listar_solicitacoes(_auth=Depends(verificar_sessao)):
    conexao = None
    try:
        conexao = obter_conexao()
        cursor = conexao.cursor(cursor_factory=RealDictCursor)
        # 🌟 Filtrado para retornar apenas registros ativos
        cursor.execute("SELECT * FROM solicitacoes WHERE ativo = 1 ORDER BY id DESC")
        resultados = cursor.fetchall()
        cursor.close()
        return resultados
    except Exception:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="Erro ao buscar solicitações.")
    finally:
        if conexao:
            conexao.close()


class AtualizarStatus(BaseModel):
    id: int
    novo_status: str


@app.put("/atualizar_status_solicitacao")
async def atualizar_status_solicitacao(dados: AtualizarStatus, _auth=Depends(verificar_sessao)):
    conexao = None
    try:
        conexao = obter_conexao()
        cursor = conexao.cursor()

        query = "UPDATE solicitacoes SET status = %s WHERE id = %s"
        cursor.execute(query, (dados.novo_status, dados.id))
        conexao.commit()
        cursor.close()

        return {"status": "sucesso", "mensagem": "Status atualizado com sucesso!"}
    except Exception:
        traceback.print_exc()
        raise HTTPException(
            status_code=500, detail="Erro ao atualizar status no banco de dados."
        )
    finally:
        if conexao:
            conexao.close()

@app.post("/criar_solicitacoes")
async def criar_solicitacoes(dados: ListaSolicitacoes, _auth=Depends(verificar_sessao)):
    try:
        with obter_conexao() as conexao:
            with conexao.cursor() as cursor:
                for card in dados.solicitacoes:
                    cursor.execute(
                        """
                        INSERT INTO solicitacoes (nome, matricula, cargo, centro_custo, projeto, kit_perifericos)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            card.nome.strip(),
                            card.matricula.strip(),
                            card.cargo.strip(),
                            card.c_custo.strip(),
                            card.projeto.strip(),
                            card.kit_perifericos.strip(),
                        ),
                    )

        logger.info("%d solicitação(ões) criada(s)", len(dados.solicitacoes))
        return {"status": "sucesso", "quantidade": len(dados.solicitacoes)}
    except Exception:
        logger.exception("Erro ao criar solicitações")
        raise HTTPException(status_code=500, detail="Erro ao criar solicitações.")


@app.get("/listar_solicitacoes")
async def listar_solicitacoes(_auth=Depends(verificar_sessao)):
    try:
        with obter_conexao() as conexao:
            with conexao.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    "SELECT id, nome, matricula, cargo, centro_custo, projeto, kit_perifericos, status FROM solicitacoes WHERE ativo = 1 ORDER BY id DESC"
                )
                solicitacoes = cursor.fetchall()

        return [
            {
                "id": row["id"],
                "nome": row["nome"],
                "matricula": row["matricula"],
                "cargo": row["cargo"],
                "centro_custo": row["centro_custo"],
                "projeto": row["projeto"],
                "kit_perifericos": row["kit_perifericos"],
                "status": row["status"],
            }
            for row in solicitacoes
        ]
    except Exception:
        logger.exception("Erro ao listar solicitações")
        raise HTTPException(status_code=500, detail="Erro ao listar solicitações.")


@app.put("/atualizar_status_solicitacao")
async def atualizar_status_solicitacao(dados: AtualizarStatus, _auth=Depends(verificar_sessao)):
    try:
        with obter_conexao() as conexao:
            with conexao.cursor() as cursor:
                cursor.execute(
                    "UPDATE solicitacoes SET status = %s WHERE id = %s AND ativo = 1",
                    (dados.novo_status, dados.id),
                )
                if cursor.rowcount == 0:
                    raise HTTPException(status_code=404, detail="Solicitação não encontrada.")

        logger.info("Status da solicitação %s atualizado para %s", dados.id, dados.novo_status)
        return {"status": "sucesso"}
    except HTTPException:
        raise
    except Exception:
        logger.exception("Erro ao atualizar status da solicitação")
        raise HTTPException(status_code=500, detail="Erro ao atualizar status.")


@app.delete("/deletar_solicitacao/{solicitacao_id}")
async def deletar_solicitacao(solicitacao_id: int):
    try:
        with obter_conexao() as conexao:
            with conexao.cursor() as cursor:
                cursor.execute(
                    "UPDATE solicitacoes SET ativo = 0 WHERE id = %s AND ativo = 1",
                    (solicitacao_id,),
                )
                if cursor.rowcount == 0:
                    raise HTTPException(status_code=404, detail="Solicitação não encontrada.")

        logger.info("Solicitação %s excluída", solicitacao_id)
        return {"status": "sucesso"}
    except HTTPException:
        raise
    except Exception:
        logger.exception("Erro ao excluir solicitação")
        raise HTTPException(status_code=500, detail="Erro ao excluir solicitação.")

