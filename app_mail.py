"""
Mailer pessoal — envio de emails via Streamlit (Gmail SMTP).

Destinatário fixo: pedroparrini1@gmail.com, com opção de incluir outro email em cópia.
Anexos vão direto no email (limite de 25 MB do Gmail).

Remetente: Gmail pessoal, autenticado com app password (definida abaixo).
"""

import io
import re
import smtplib
import ssl
import zipfile
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr

import streamlit as st

# ----------------------------------------------------------------------------
# Configuração
# ----------------------------------------------------------------------------
st.set_page_config(page_title="Mailer", layout="centered")

DESTINATARIO = "pedroparrini1@gmail.com"
GMAIL_LIMIT_MB = 25
GMAIL_LIMIT_BYTES = GMAIL_LIMIT_MB * 1024 * 1024
SMTP_HOST = "smtp.gmail.com"
PORTAS = (465, 587)  # tenta SSL direto; se o Gmail derrubar, tenta STARTTLS

# Conta que ENVIA os emails (pode ser a mesma do destinatário)
EMAIL_ORIGEM = "pedroparrini1@gmail.com"
# App password de 16 letras gerada em myaccount.google.com/apppasswords
SENHA_APP = "zocmjmbgjwxnnvwd"

# ----------------------------------------------------------------------------
# Utilitários
# ----------------------------------------------------------------------------
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def tamanho_legivel(n_bytes: float) -> str:
    for unidade in ["B", "KB", "MB", "GB"]:
        if n_bytes < 1024 or unidade == "GB":
            return f"{n_bytes:.1f} {unidade}" if unidade != "B" else f"{int(n_bytes)} B"
        n_bytes /= 1024
    return f"{n_bytes:.1f} GB"


# ----------------------------------------------------------------------------
# Email
# ----------------------------------------------------------------------------
def montar_mensagem(
    remetente: str,
    cc: str,
    assunto: str,
    corpo: str,
    arquivos,
    compactar: bool,
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr(("Pedro Parrini", remetente))
    msg["To"] = DESTINATARIO
    if cc:
        msg["Cc"] = cc
    msg["Subject"] = assunto

    msg.set_content(corpo or "")

    if arquivos:
        if compactar and len(arquivos) > 1:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                for f in arquivos:
                    zf.writestr(f.name, f.getvalue())
            buffer.seek(0)
            nome_zip = f"anexos_{datetime.now():%Y%m%d_%H%M%S}.zip"
            msg.add_attachment(
                buffer.read(), maintype="application", subtype="zip", filename=nome_zip
            )
        else:
            for f in arquivos:
                dados = f.getvalue()
                tipo = f.type or "application/octet-stream"
                maintype, _, subtype = tipo.partition("/")
                if not subtype:
                    maintype, subtype = "application", "octet-stream"
                msg.add_attachment(
                    dados, maintype=maintype, subtype=subtype, filename=f.name
                )
    return msg


def _conectar(porta: int, etapas: list, timeout: int = 30) -> smtplib.SMTP:
    """Abre a conexão com o Gmail e registra em `etapas` o passo em andamento."""
    ctx = ssl.create_default_context()
    etapas.append("conectar")
    if porta == 465:
        server = smtplib.SMTP_SSL(SMTP_HOST, 465, context=ctx, timeout=timeout)
    else:
        server = smtplib.SMTP(SMTP_HOST, 587, timeout=timeout)
        etapas.append("starttls")
        server.ehlo()
        server.starttls(context=ctx)
    etapas.append("ehlo")
    server.ehlo()
    return server


def _fechar(server):
    if server is None:
        return
    try:
        server.quit()
    except Exception:
        try:
            server.close()
        except Exception:
            pass


def enviar_email(msg: EmailMessage, remetente: str, senha: str) -> int:
    """Envia o email. Se a conexão cair ANTES do login, tenta a outra porta.
    (Nunca reenvia depois do login, para não duplicar o email.)"""
    ultimo_erro = None
    for porta in PORTAS:
        server = None
        try:
            server = _conectar(porta, [])
            server.login(remetente, senha)
        except smtplib.SMTPAuthenticationError:
            _fechar(server)
            raise
        except OSError as exc:  # inclui SMTPServerDisconnected, timeout, recusa
            _fechar(server)
            ultimo_erro = exc
            continue
        try:
            server.send_message(msg)
        finally:
            _fechar(server)
        return porta
    raise ultimo_erro


def diagnosticar(remetente: str, senha: str):
    """Testa conexão + login (sem enviar nada) nas duas portas."""
    resultados = []
    for porta in PORTAS:
        etapas = []
        server = None
        try:
            server = _conectar(porta, etapas)
            etapas.append("login")
            server.login(remetente, senha)
            resultados.append((porta, True, "Conexão e login OK"))
        except Exception as exc:
            etapa = etapas[-1] if etapas else "conectar"
            resultados.append(
                (porta, False, f"Falhou na etapa '{etapa}': {type(exc).__name__}: {exc}")
            )
        finally:
            _fechar(server)
    return resultados


# ----------------------------------------------------------------------------
# Interface
# ----------------------------------------------------------------------------
st.title("Enviar email")
st.caption(f"Para: {DESTINATARIO}")

if not EMAIL_ORIGEM or not SENHA_APP or SENHA_APP.startswith("COLE_AQUI"):
    st.error("Credenciais não configuradas. Preencha EMAIL_ORIGEM e SENHA_APP no código.")
    st.stop()

with st.form("form_email", clear_on_submit=False):
    cc = st.text_input("Cópia (CC)", placeholder="opcional — outro email em cópia")

    assunto = st.text_input("Assunto *", placeholder="Assunto do email")

    corpo = st.text_area("Mensagem", placeholder="Escreva sua mensagem aqui...", height=200)

    arquivos = st.file_uploader(
        "Anexos",
        accept_multiple_files=True,
        help=f"Qualquer tipo de arquivo, até {GMAIL_LIMIT_MB} MB no total.",
    )

    compactar = st.checkbox(
        "Compactar todos os anexos em um único .zip",
        value=False,
    )

    enviado = st.form_submit_button("Enviar", use_container_width=True, type="primary")

# ----------------------------------------------------------------------------
# Validação e envio
# ----------------------------------------------------------------------------
if enviado:
    erros = []

    cc = cc.strip()
    if cc and not EMAIL_RE.match(cc):
        erros.append(f"Email em cópia inválido: {cc}")

    if not assunto.strip():
        erros.append("O assunto é obrigatório.")

    total_bytes = sum(len(f.getvalue()) for f in arquivos) if arquivos else 0
    if total_bytes > GMAIL_LIMIT_BYTES:
        erros.append(
            f"Anexos somam {tamanho_legivel(total_bytes)} — acima do limite de "
            f"{GMAIL_LIMIT_MB} MB do Gmail. Reduza o tamanho dos anexos."
        )

    for e in erros:
        st.error(e)

    if not erros:
        try:
            with st.spinner("Enviando email..."):
                msg = montar_mensagem(
                    EMAIL_ORIGEM,
                    cc,
                    assunto.strip(),
                    corpo,
                    arquivos,
                    compactar,
                )
                enviar_email(msg, EMAIL_ORIGEM, SENHA_APP)
        except smtplib.SMTPAuthenticationError:
            st.error(
                "Falha de autenticação no Gmail. Confira EMAIL_ORIGEM e SENHA_APP no código "
                "(app password gerada em myaccount.google.com/apppasswords, com verificação "
                "em 2 etapas ativa)."
            )
        except smtplib.SMTPServerDisconnected:
            st.error(
                "O Gmail encerrou a conexão sem resposta (nas portas 465 e 587). "
                "Normalmente é conta bloqueada/suspensa, app password revogada ou o IP "
                "do servidor bloqueado. Use o diagnóstico abaixo."
            )
        except smtplib.SMTPRecipientsRefused:
            st.error("O servidor recusou os destinatários.")
        except Exception as exc:
            st.error(f"Erro ao enviar: {type(exc).__name__}: {exc}")
        else:
            destino = DESTINATARIO + (f" (cc: {cc})" if cc else "")
            if arquivos:
                st.success(
                    f"Email enviado para {destino} com {len(arquivos)} anexo(s) "
                    f"({tamanho_legivel(total_bytes)})."
                )
            else:
                st.success(f"Email enviado para {destino}.")

# ----------------------------------------------------------------------------
# Diagnóstico (não envia email; só testa conexão e login)
# ----------------------------------------------------------------------------
with st.expander("Diagnóstico de conexão"):
    st.caption(f"Remetente configurado: {EMAIL_ORIGEM}")
    if st.button("Testar conexão com o Gmail"):
        with st.spinner("Testando portas 465 e 587..."):
            for porta, ok, detalhe in diagnosticar(EMAIL_ORIGEM, SENHA_APP):
                (st.success if ok else st.error)(f"Porta {porta}: {detalhe}")
