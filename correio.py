"""Envio de e-mail por SMTP (ex.: Brevo). Sem SMTP configurado, a mensagem aparece no terminal."""
import logging
import smtplib
import ssl
from email.message import EmailMessage
from flask import current_app

log = logging.getLogger("sisot")


def enviar(para, assunto, texto):
    c = current_app.config
    if c["TESTE"]:
        c["CAIXA"].append(dict(para=para, assunto=assunto, texto=texto))
        return True
    if not c["SMTP_HOST"]:
        log.warning("E-MAIL NÃO ENVIADO (SMTP não configurado) para %s: %s\n%s", para, assunto, texto)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = c["EMAIL_REMETENTE"], para, f"[SISOT] {assunto}"
    msg.set_content(texto + "\n\n-- \nMensagem automática do SISOT. Não responda.")
    try:
        ctx = ssl.create_default_context()
        if c["SMTP_PORTA"] == 465:
            s = smtplib.SMTP_SSL(c["SMTP_HOST"], 465, timeout=20, context=ctx)
        else:
            s = smtplib.SMTP(c["SMTP_HOST"], c["SMTP_PORTA"], timeout=20)
            s.starttls(context=ctx)
        with s:
            s.login(c["SMTP_USUARIO"], c["SMTP_SENHA"])
            s.send_message(msg)
        return True
    except (OSError, smtplib.SMTPException) as e:
        log.error("Falha ao enviar e-mail para %s: %s", para, e)
        return False
