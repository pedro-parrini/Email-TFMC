"""
Mailer pessoal — envio de emails via Streamlit (Gmail SMTP).

Destinatário fixo: pedroparrini1@gmail.com, com opção de incluir outro email em cópia.
Anexos vão direto no email (limite de 25 MB do Gmail).

Credenciais: lidas de st.secrets se existirem (.streamlit/secrets.toml ou
Secrets no Streamlit Cloud); caso contrário, usa os valores definidos abaixo.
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

EMAIL_ORIGEM = "pedro.parrini@equityrio.com.br"
SENHA_APP = "upvz ljbh zszn kipb"

try:
    EMAIL_ORIGEM = st.secrets["gmail"]["email"]
    SENHA_APP = st.secrets["gmail"]["app_password"]
except (KeyError, FileNotFoundError):
    pass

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


def enviar_email(msg: EmailMessage, remetente: str, senha: str):
    contexto = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=contexto, timeout=60) as server:
        server.login(remetente, senha)
        server.send_message(msg)


# ----------------------------------------------------------------------------
# Interface
# ----------------------------------------------------------------------------
st.title("Enviar email")
st.caption(f"Para: {DESTINATARIO}")

if not EMAIL_ORIGEM or not SENHA_APP:
    st.error("Credenciais não configuradas. Defina email e app password no código ou em st.secrets.")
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
                "Falha de autenticação no Gmail. Verifique o email e o app password "
                "(gerado em myaccount.google.com/apppasswords, com verificação em 2 etapas ativa)."
            )
        except smtplib.SMTPRecipientsRefused:
            st.error("O servidor recusou os destinatários.")
        except Exception as exc:
            st.error(f"Erro ao enviar: {exc}")
        else:
            destino = DESTINATARIO + (f" (cc: {cc})" if cc else "")
            if arquivos:
                st.success(
                    f"Email enviado para {destino} com {len(arquivos)} anexo(s) "
                    f"({tamanho_legivel(total_bytes)})."
                )
            else:
                st.success(f"Email enviado para {destino}.")
