import os
import re
import sys
import pyotp
import pytest
import sqlalchemy as sa
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import criar_app
from banco import criar_motor, meta
from dados_demo import preencher

SENHA = "frase-de-teste-segura"
BANCOS = ["sqlite"] + (["postgres"] if os.environ.get("SISOT_TESTE_PG") else [])


@pytest.fixture(params=BANCOS)
def app(request, tmp_path):
    url = os.environ["SISOT_TESTE_PG"] if request.param == "postgres" else f"sqlite:///{tmp_path}/t.db"
    if request.param == "postgres":
        meta.drop_all(criar_motor(url))
    a = criar_app({"DATABASE_URL": url, "TESTE": True, "CAIXA": [], "TAREFA_TOKEN": "token-teste",
                   "URL_BASE": "http://localhost"})
    with a.app_context():
        preencher()
    return a


def csrf(c):
    return re.search(r'name="csrf" content="(\w+)"', c.get("/privacidade").text).group(1)


def postar(c, url, seguir=True, **d):
    return c.post(url, data={"csrf": csrf(c), **d}, follow_redirects=seguir)


def link_do_email(app):
    return re.search(r"http://localhost(/definir-senha/\S+)", app.config["CAIXA"][-1]["texto"]).group(1)


@pytest.fixture
def adm(app):
    c = app.test_client()
    postar(c, "/primeiro-acesso", login="admin", nome="Admin", email="admin@exemplo.com", senha=SENHA)
    assert "Painel" in postar(c, "/entrar", login="admin", senha=SENHA).text
    return c


def novo_usuario(app, adm, login, perfil):
    postar(adm, "/usuarios", acao="criar", login=login, nome=login, email=f"{login}@exemplo.com", perfil=perfil)
    postar(app.test_client(), link_do_email(app), senha=SENHA, confirma=SENHA)
    c = app.test_client()
    postar(c, "/entrar", login=login, senha=SENHA)
    return c


def sql(app, q, **p):
    with app.app_context():
        from banco import db
        r = db().ex(q, **p)
        linhas = r.mappings().all() if r.returns_rows else None
        db().commit()
        return linhas
