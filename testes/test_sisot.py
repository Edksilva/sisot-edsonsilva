import io
import re
import time
import zipfile
from datetime import date, datetime, timedelta
import pyotp
import regras
from acesso import csv_seguro
from conftest import SENHA, csrf, link_do_email, novo_usuario, postar, sql
from modulos import MODULOS


# ---------- Regras técnicas ----------
def test_prazos():
    assert regras.prazo_cat(date(2026, 12, 18)) == date(2026, 12, 21)
    assert regras.prazo_cat(date(2026, 12, 18), fatal=True) == date(2026, 12, 18)
    assert regras.prazo_esocial_dia15(date(2026, 12, 31)) == date(2027, 1, 15)
    assert regras.somar_meses(date(2024, 2, 29), 12) == date(2025, 2, 28)


def test_matriz_e_taxas():
    assert [regras.nivel_risco(*x) for x in [(1, 4), (1, 5), (2, 5), (4, 4)]] == ["Baixo", "Moderado", "Alto", "Crítico"]
    assert regras.taxas(2, 10, 200000) == (10.0, 50.0)


def test_espaco_confinado():
    agora = regras.agora()
    pt = dict(tipo="Espaço confinado", checklist="|".join(regras.CHECKLIST["Espaço confinado"]), inicio=agora.isoformat(),
              fim=(agora + timedelta(hours=2)).isoformat(), executante_id=1, acompanhante_id=2, oxigenio=20.9, observacao=None)
    sim = lambda *a: True
    assert regras.bloqueios_pt(pt, sim, sim) == []
    for muda in (dict(oxigenio=18), dict(oxigenio=None), dict(oxigenio=20.0), dict(acompanhante_id=1)):
        assert len(regras.bloqueios_pt({**pt, **muda}, sim, sim)) == 1, muda


# ---------- Telas ----------
def test_todas_as_telas(adm):
    for m in MODULOS:
        for u in (f"/m/{m}", f"/m/{m}/novo", f"/m/{m}?formato=csv", f"/m/{m}?busca=a"):
            assert adm.get(u).status_code == 200, u
    for u in ("/", "/normas", "/usuarios", "/auditoria", "/pt/1", "/m/entregas/1", "/m/funcionarios/1",
              "/auditoria?formato=csv", "/relatorios", "/conta", "/privacidade", "/saude"):
        assert adm.get(u).status_code == 200, u


def test_pdfs(adm):
    for u in ("/relatorios/pgr", "/relatorios/pendencias", "/relatorios/pt/1", "/relatorios/ficha-epi?funcionario=1"):
        r = adm.get(u)
        assert r.status_code == 200 and r.data.startswith(b"%PDF") and r.mimetype == "application/pdf", u


def test_sem_login_nao_entra(app):
    assert app.test_client().get("/m/funcionarios").status_code == 302


def test_csrf(adm):
    assert adm.post("/m/horas/novo", data={"mes": "2026-01-01", "horas": 1}).status_code == 400


def test_cabecalhos(adm):
    r = adm.get("/")
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"] and r.headers["Cache-Control"] == "no-store"


# ---------- Login e contas ----------
def test_chave_de_primeiro_acesso(app):
    app.config["CHAVE_PRIMEIRO_ACESSO"] = "chave-secreta-do-deploy"
    c = app.test_client()
    r = postar(c, "/primeiro-acesso", login="admin", nome="A", email="a@exemplo.com", senha=SENHA, chave="errada")
    assert "Chave de primeiro acesso incorreta" in r.text
    postar(c, "/primeiro-acesso", login="admin", nome="A", email="a@exemplo.com", senha=SENHA, chave="chave-secreta-do-deploy")
    assert "Painel" in postar(c, "/entrar", login="admin", senha=SENHA).text


def test_senha_fraca(app):
    r = postar(app.test_client(), "/primeiro-acesso", login="admin", nome="A", email="a@exemplo.com", senha="1234567890")
    assert "menos previsível" in r.text


def test_bloqueio_apos_5_falhas(app, adm):
    c = app.test_client()
    for _ in range(5):
        postar(c, "/entrar", login="admin", senha="errada-errada")
    assert postar(c, "/entrar", login="admin", senha=SENHA).status_code == 429


def test_convite_e_perfil_consulta(app, adm):
    c = novo_usuario(app, adm, "leitor", "consulta")
    assert c.get("/m/funcionarios").status_code == 200
    for u in ("/m/exames", "/m/exames?formato=csv", "/auditoria", "/m/riscos/1", "/backup",
              "/relatorios/ficha-epi?funcionario=1", "/funcionarios/1/dados"):
        assert c.get(u).status_code == 403, u
    assert "Exame de" not in c.get("/").text
    assert postar(c, "/pt/1", acao="cancelar").status_code == 403


def test_redefinir_senha_por_email(app, adm):
    c = app.test_client()
    postar(c, "/esqueci", login="admin@exemplo.com")
    link = link_do_email(app)
    nova = "outra-frase-bem-segura"
    assert "Senha definida" in postar(c, link, senha=nova, confirma=nova).text
    assert "inválido" in postar(c, link, senha=nova, confirma=nova).text  # o link só vale uma vez
    assert adm.get("/").status_code == 302  # a sessão antiga caiu
    assert "Painel" in postar(c, "/entrar", login="admin", senha=nova).text


def test_esqueci_nao_revela_usuario(app):
    r = postar(app.test_client(), "/esqueci", login="ninguem")
    assert "Se o usuário existir" in r.text and not app.config["CAIXA"]


def test_dois_fatores(app, adm):
    adm.get("/conta")
    with adm.session_transaction() as s:
        segredo = s["novo_totp"]
    r = postar(adm, "/conta", acao="ativar_2fa", codigo=pyotp.TOTP(segredo).now())
    codigos = re.findall(r"<code>([0-9a-f]{6}-[0-9a-f]{6})</code>", r.text)
    assert len(codigos) == 8
    c = app.test_client()
    postar(c, "/entrar", login="admin", senha=SENHA)
    assert "Código incorreto" in postar(c, "/entrar/codigo", codigo="000000").text
    assert "Painel" in postar(c, "/entrar/codigo", codigo=codigos[0]).text
    c2 = app.test_client()
    postar(c2, "/entrar", login="admin", senha=SENHA)
    assert "Código incorreto" in postar(c2, "/entrar/codigo", codigo=codigos[0]).text  # código de recuperação vale 1 vez
    sql(app, "UPDATE usuarios SET totp_ultimo=0")  # simula 30 segundos depois da ativação
    assert "Painel" in postar(c2, "/entrar/codigo", codigo=pyotp.TOTP(segredo).now()).text
    c3 = app.test_client()
    postar(c3, "/entrar", login="admin", senha=SENHA)
    assert "Código incorreto" in postar(c3, "/entrar/codigo", codigo=pyotp.TOTP(segredo).now()).text  # sem repetir código


def test_exigir_2fa(app, adm):
    app.config["EXIGIR_2FA"] = True
    r = adm.get("/m/funcionarios", follow_redirects=True)
    assert "Ative a verificação em duas etapas" in r.text


def test_admin_desativa_usuario(app, adm):
    c = novo_usuario(app, adm, "tec", "tecnico")
    assert c.get("/m/riscos/1").status_code == 200
    uid = sql(app, "SELECT id FROM usuarios WHERE login='tec'")[0]["id"]
    postar(adm, "/usuarios", acao="alternar", id=uid)
    assert c.get("/m/riscos/1").status_code == 302


# ---------- Regras nas telas ----------
def test_entrega_baixa_estoque(app, adm):
    d = dict(funcionario_id=1, epi_id=1, data=regras.hoje().isoformat(), motivo="Dano", orientado="Sim")
    postar(adm, "/m/entregas/novo", quantidade=3, **d)
    assert sql(app, "SELECT estoque FROM epis WHERE id=1")[0]["estoque"] == 5
    assert "Estoque insuficiente" in postar(adm, "/m/entregas/novo", quantidade=99, **d).text
    assert sql(app, "SELECT estoque FROM epis WHERE id=1")[0]["estoque"] == 5
    assert postar(adm, "/m/entregas/1", quantidade=1, **d).status_code == 403


def test_treinamento_nao_passa_da_norma(app, adm):
    postar(adm, "/m/treinamentos/novo", funcionario_id=1, curso="NR-35 Trabalho em altura", data="2026-01-10",
           horas=8, instrutor="Z", vencimento="2035-01-01")
    assert sql(app, "SELECT vencimento FROM treinamentos ORDER BY id DESC LIMIT 1")[0]["vencimento"] == "2028-01-10"


def test_pt_eletrica(app, adm):
    itens = regras.CHECKLIST["Eletricidade"]
    assert "Checklist incompleto" in postar(adm, "/pt/1", acao="liberar", item=itens[:-1]).text
    assert "PT liberada" in postar(adm, "/pt/1", acao="liberar", item=itens).text
    assert postar(adm, "/m/permissoes/1", tipo="Eletricidade").status_code == 403
    assert "PT encerrada" in postar(adm, "/pt/1", acao="encerrar").text


def test_pt_barra_treino_vencido(app, adm):
    sql(app, "UPDATE treinamentos SET vencimento='2020-01-01' WHERE funcionario_id=2")
    assert "sem treinamento válido" in postar(adm, "/pt/1", acao="liberar", item=regras.CHECKLIST["Eletricidade"]).text


def test_texto_malicioso(app, adm):
    postar(adm, "/m/unidades/novo", nome="<script>alert(1)</script>", prontuario="Sim", unifilar="Sim")
    assert "<script>alert" not in adm.get("/m/unidades").text
    assert csv_seguro("=1+1") == "'=1+1"


# ---------- Anexos, backup, LGPD ----------
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


def test_anexos(app, adm):
    r = adm.post("/anexos/exames/1", data={"csrf": csrf(adm), "arquivo": (io.BytesIO(PNG), "aso.png")},
                 content_type="multipart/form-data", follow_redirects=True)
    assert "Arquivo anexado" in r.text
    falso = adm.post("/anexos/exames/1", data={"csrf": csrf(adm), "arquivo": (io.BytesIO(b"MZ programa"), "foto.png")},
                     content_type="multipart/form-data", follow_redirects=True)
    assert "somente PDF, JPG ou PNG" in falso.text
    aid = sql(app, "SELECT id FROM anexos")[0]["id"]
    b = adm.get(f"/anexos/{aid}")
    assert b.data == PNG and "attachment" in b.headers["Content-Disposition"]
    leitor = novo_usuario(app, adm, "leitor", "consulta")
    assert leitor.get(f"/anexos/{aid}").status_code == 403  # anexo de exame é dado de saúde


def test_backup_e_dados_do_titular(adm):
    z = zipfile.ZipFile(io.BytesIO(adm.get("/backup").data))
    assert "funcionarios.csv" in z.namelist() and "senha" not in z.read("usuarios.csv").decode()
    assert "Trabalhador Exemplo A" in adm.get("/funcionarios/1/dados").data.decode()


def test_tarefa_de_alertas(app, adm):
    c = app.test_client()
    assert c.post("/tarefas/alertas").status_code == 403
    r = c.post("/tarefas/alertas", headers={"Authorization": "Bearer token-teste"}).get_json()
    assert r["emails"] == 1 and "pendência" in app.config["CAIXA"][-1]["assunto"]
    assert c.post("/tarefas/alertas", headers={"Authorization": "Bearer token-teste"}).get_json()["situacao"] == "já enviado hoje"


def test_auditoria_detecta_alteracao(app, adm):
    from banco import auditoria_integra, db
    with app.app_context():
        assert auditoria_integra()
        db().ex("UPDATE auditoria SET usuario='outro' WHERE id=1")
        assert not auditoria_integra()
