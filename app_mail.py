"""
BANKA Mailer — Sistema de envio de emails via Streamlit
Envio pelo Gmail (SMTP) com múltiplos destinatários e anexos de qualquer tipo.

Credenciais: lidas de st.secrets (NUNCA hardcode no código, pois o repositório
ficará público no GitHub). Veja instruções no README / secrets.toml.example.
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
# Configuração da página
# ----------------------------------------------------------------------------
st.set_page_config(
    page_title="BANKA Mailer",
    page_icon="📮",
    layout="centered",
)

GMAIL_LIMIT_MB = 25  # limite de anexos do Gmail por mensagem

# ----------------------------------------------------------------------------
# Credenciais
# Sistema de teste: credenciais direto no código, conforme solicitado.
# Se um dia existir .streamlit/secrets.toml ou secrets no Streamlit Cloud,
# eles têm prioridade — basta preencher [gmail] email / app_password lá.
# ----------------------------------------------------------------------------
EMAIL_ORIGEM = "pedro.parrini@equityrio.com.br"
SENHA_APP = "upvz ljbh zszn kipb"

try:
    EMAIL_ORIGEM = st.secrets["gmail"]["email"]
    SENHA_APP = st.secrets["gmail"]["app_password"]
except (KeyError, FileNotFoundError):
    pass  # sem secrets configurados: usa os valores acima

# ----------------------------------------------------------------------------
# Utilitários
# ----------------------------------------------------------------------------
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def parse_emails(texto: str) -> tuple[list[str], list[str]]:
    """Aceita emails separados por vírgula, ponto-e-vírgula, espaço ou quebra de linha.
    Retorna (válidos, inválidos)."""
    if not texto:
        return [], []
    brutos = re.split(r"[,\n;\s]+", texto.strip())
    validos, invalidos = [], []
    for e in brutos:
        e = e.strip()
        if not e:
            continue
        (validos if EMAIL_RE.match(e) else invalidos).append(e)
    # remove duplicados preservando ordem
    vistos = set()
    validos = [e for e in validos if not (e.lower() in vistos or vistos.add(e.lower()))]
    return validos, invalidos


def tamanho_legivel(n_bytes: int) -> str:
    for unidade in ["B", "KB", "MB", "GB"]:
        if n_bytes < 1024 or unidade == "GB":
            return f"{n_bytes:.1f} {unidade}" if unidade != "B" else f"{n_bytes} B"
        n_bytes /= 1024


def montar_mensagem(
    remetente: str,
    nome_exibicao: str,
    destinatarios: list[str],
    cc: list[str],
    bcc: list[str],
    assunto: str,
    corpo: str,
    arquivos,
    compactar: bool,
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((nome_exibicao or remetente, remetente))
    msg["To"] = ", ".join(destinatarios)
    if cc:
        msg["Cc"] = ", ".join(cc)
    if bcc:
        msg["Bcc"] = ", ".join(bcc)
    msg["Subject"] = assunto

    msg.set_content(corpo or "")

    if arquivos:
        if compactar and len(arquivos) > 1:
            # Junta tudo em um único .zip (útil para "pastas" enviadas como vários arquivos)
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                for f in arquivos:
                    zf.writestr(f.name, f.getvalue())
            buffer.seek(0)
            nome_zip = f"anexos_{datetime.now():%Y%m%d_%H%M%S}.zip"
            msg.add_attachment(
                buffer.read(),
                maintype="application",
                subtype="zip",
                filename=nome_zip,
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
st.title("📮 BANKA Mailer")
st.caption("Envio de emails com anexos direto do navegador")

if not EMAIL_ORIGEM or not SENHA_APP:
    st.error(
        "**Credenciais não configuradas.** "
        "Configure `[gmail] email` e `app_password` em `st.secrets` "
        "(localmente em `.streamlit/secrets.toml`; no Streamlit Cloud, em "
        "*App settings → Secrets*). Veja o arquivo `secrets.toml.example` no repositório."
    )
    st.stop()

st.success(f"Enviando como **{EMAIL_ORIGEM}**")

with st.form("form_email", clear_on_submit=False):
    nome_exibicao = st.text_input(
        "Nome do remetente (exibição)", value="BANKA", help="Nome que aparece na caixa de entrada do destinatário."
    )

    destinatarios_txt = st.text_area(
        "Destinatários *",
        placeholder="um@exemplo.com, dois@exemplo.com\ntres@exemplo.com",
        help="Separe por vírgula, ponto-e-vírgula, espaço ou quebra de linha.",
        height=80,
    )

    col_cc, col_bcc = st.columns(2)
    with col_cc:
        cc_txt = st.text_input("CC", placeholder="opcional")
    with col_bcc:
        bcc_txt = st.text_input("CCO (BCC)", placeholder="opcional")

    assunto = st.text_input("Assunto *", placeholder="Assunto do email")

    corpo = st.text_area(
        "Mensagem",
        placeholder="Escreva sua mensagem aqui...",
        height=200,
    )

    arquivos = st.file_uploader(
        "Anexos",
        accept_multiple_files=True,
        help=(
            "Qualquer tipo de arquivo. Para enviar uma **pasta**, selecione todos os "
            "arquivos dela de uma vez (Ctrl+A dentro da pasta) ou compacte-a em .zip antes. "
            f"Limite do Gmail: {GMAIL_LIMIT_MB} MB por email."
        ),
    )

    compactar = st.checkbox(
        "Compactar todos os anexos em um único .zip",
        value=False,
        help="Recomendado ao enviar muitos arquivos de uma pasta.",
    )

    enviado = st.form_submit_button("📤 Enviar email", use_container_width=True, type="primary")

# ----------------------------------------------------------------------------
# Validação e envio
# ----------------------------------------------------------------------------
if enviado:
    erros = []

    dest_validos, dest_invalidos = parse_emails(destinatarios_txt)
    cc_validos, cc_invalidos = parse_emails(cc_txt)
    bcc_validos, bcc_invalidos = parse_emails(bcc_txt)

    if not dest_validos:
        erros.append("Informe ao menos um destinatário válido.")
    if dest_invalidos or cc_invalidos or bcc_invalidos:
        erros.append(
            "Emails inválidos ignorados: "
            + ", ".join(dest_invalidos + cc_invalidos + bcc_invalidos)
        )
    if not assunto.strip():
        erros.append("O assunto é obrigatório.")

    total_bytes = sum(len(f.getvalue()) for f in arquivos) if arquivos else 0
    if total_bytes > GMAIL_LIMIT_MB * 1024 * 1024:
        erros.append(
            f"Anexos somam {tamanho_legivel(total_bytes)} — acima do limite de "
            f"{GMAIL_LIMIT_MB} MB do Gmail. Remova arquivos ou envie em partes."
        )

    bloqueantes = [e for e in erros if "ignorados" not in e]
    for e in erros:
        (st.error if e in bloqueantes else st.warning)(e)

    if not bloqueantes:
        with st.spinner("Enviando..."):
            try:
                msg = montar_mensagem(
                    EMAIL_ORIGEM,
                    nome_exibicao.strip(),
                    dest_validos,
                    cc_validos,
                    bcc_validos,
                    assunto.strip(),
                    corpo,
                    arquivos,
                    compactar,
                )
                enviar_email(msg, EMAIL_ORIGEM, SENHA_APP)
            except smtplib.SMTPAuthenticationError:
                st.error(
                    "Falha de autenticação no Gmail. Verifique o email e o app password "
                    "em st.secrets (o app password deve ser gerado em "
                    "myaccount.google.com/apppasswords, com verificação em 2 etapas ativa)."
                )
            except smtplib.SMTPRecipientsRefused:
                st.error("O servidor recusou os destinatários informados.")
            except Exception as exc:
                st.error(f"Erro ao enviar: {exc}")
            else:
                total = len(dest_validos) + len(cc_validos) + len(bcc_validos)
                st.success(
                    f"✅ Email enviado para {total} destinatário(s)"
                    + (f" com {len(arquivos)} anexo(s) ({tamanho_legivel(total_bytes)})." if arquivos else ".")
                )
                st.balloons()

# ----------------------------------------------------------------------------
# Rodapé
# ----------------------------------------------------------------------------
st.divider()
st.caption(
    "💡 Dica: o histórico de envios fica na pasta **Enviados** da conta Gmail utilizada."
)
