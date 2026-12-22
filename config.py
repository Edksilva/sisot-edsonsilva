"""Configuração lida de variáveis de ambiente. No seu computador nada é obrigatório.
Na internet (SISOT_AMBIENTE=producao) as variáveis essenciais precisam existir."""
import os
import secrets

try:  # no computador, lê o arquivo .env se existir (ele nunca vai para o GitHub)
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

OBRIGATORIAS = ["SECRET_KEY", "DATABASE_URL", "URL_BASE", "CHAVE_PRIMEIRO_ACESSO"]


def montar(pasta):
    e = os.environ.get
    prod = e("SISOT_AMBIENTE", "desenvolvimento") == "producao"
    if prod:
        faltam = [k for k in OBRIGATORIAS if not e(k)]
        if faltam:
            raise RuntimeError("Configure as variáveis de ambiente: " + ", ".join(faltam))
        if len(e("SECRET_KEY")) < 32:
            raise RuntimeError("SECRET_KEY precisa de pelo menos 32 caracteres")
    chave = e("SECRET_KEY")
    if not chave:  # no computador, a chave nasce na pasta instance e nunca vai para o GitHub
        arq = os.path.join(pasta, "chave.txt")
        if not os.path.exists(arq):
            with open(arq, "w") as f:
                f.write(secrets.token_hex(32))
        with open(arq) as f:
            chave = f.read().strip()
    return dict(
        PRODUCAO=prod, SECRET_KEY=chave,
        DATABASE_URL=e("DATABASE_URL") or "sqlite:///" + os.path.join(pasta, "sisot.db"),
        URL_BASE=(e("URL_BASE") or "http://127.0.0.1:5000").rstrip("/"),
        EMPRESA=e("EMPRESA_NOME", "Empresa não configurada"),
        ENCARREGADO_NOME=e("ENCARREGADO_NOME", ""), ENCARREGADO_EMAIL=e("ENCARREGADO_EMAIL", ""),
        SMTP_HOST=e("SMTP_HOST", ""), SMTP_PORTA=int(e("SMTP_PORTA", "587")),
        SMTP_USUARIO=e("SMTP_USUARIO", ""), SMTP_SENHA=e("SMTP_SENHA", ""), EMAIL_REMETENTE=e("EMAIL_REMETENTE", ""),
        TAREFA_TOKEN=e("TAREFA_TOKEN", ""), CHAVE_PRIMEIRO_ACESSO=e("CHAVE_PRIMEIRO_ACESSO", ""),
        EXIGIR_2FA=e("EXIGIR_2FA", "1" if prod else "0") == "1",
        COTA_ANEXOS_MB=int(e("COTA_ANEXOS_MB", "700")),
        TESTE=False,
        # Cookies e sessão
        SESSION_COOKIE_NAME="__Host-sisot" if prod else "sisot",
        SESSION_COOKIE_SECURE=prod, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=30 * 60,
        MAX_CONTENT_LENGTH=6 * 1024 * 1024,
        PREFERRED_URL_SCHEME="https" if prod else "http",
    )
