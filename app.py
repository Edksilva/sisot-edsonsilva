"""SISOT - Sistema Integrado de Segurança Ocupacional e Tecnologia | EDSONSILVA"""
import logging
import math
import os
import secrets
import sys
from datetime import date, datetime
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.middleware.proxy_fix import ProxyFix
import config
import contas
import extras
import regras
import relatorios
from acesso import baixar_csv, br, exige, pode_ver, refs
from banco import (alertas, aso_ok, auditar, auditoria_integra, criar_motor, db, fechar, meta, treino_ok)
from modulos import MODULOS
from normas import EXIGENCIAS
from regras import agora, hoje

LIVRES = {"static", "entrar", "entrar_codigo", "primeiro_acesso", "esqueci", "definir_senha", "privacidade",
          "saude", "tarefa_alertas", "sair"}


def criar_app(cfg=None):
    app = Flask(__name__)
    pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "instance")
    os.makedirs(pasta, exist_ok=True)
    app.config.update(config.montar(pasta))
    app.config.update(cfg or {})
    if app.config["PRODUCAO"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)  # o Render fica na frente do SISOT
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(levelname)s %(message)s")
    app.extensions["motor"] = criar_motor(app.config["DATABASE_URL"])
    meta.create_all(app.extensions["motor"])
    app.extensions["motor"].dispose()  # cada processo do gunicorn abre as próprias conexões
    registrar_rotas(app)
    contas.registrar(app)
    extras.registrar(app)
    relatorios.registrar(app)
    return app


def ler_formulario(modulo):
    """Confere cada campo no servidor. Nunca confie só no navegador."""
    dados, erros = {}, []
    for nome, rotulo, tipo, obr, op in modulo["campos"]:
        v = request.form.get(nome, "").strip()
        if not v:
            if obr:
                erros.append(f"Preencha: {rotulo}")
            dados[nome] = None
            continue
        try:
            if tipo in ("int", "ref"):
                v = int(v)
            elif tipo == "num":
                v = float(v.replace(",", "."))
            elif tipo == "data":
                v = date.fromisoformat(v).isoformat()
            elif tipo == "datahora":
                v = datetime.fromisoformat(v).isoformat(timespec="minutes")
            if tipo in ("int", "num") and (not math.isfinite(v) or v < 0 or v > 1e9):
                raise ValueError
            if tipo == "opcao" and v not in op:
                raise ValueError
            if tipo == "ref" and not db().um(f"SELECT id FROM {op} WHERE id=:i", i=v):
                raise ValueError
            if isinstance(v, str) and len(v) > 2000:
                raise ValueError
        except ValueError:
            erros.append(f"Valor inválido: {rotulo}")
        dados[nome] = v
    return dados, erros


def regras_do_modulo(nome, d):
    """Regras técnicas aplicadas antes de salvar."""
    h = hoje().isoformat()
    if nome == "epis" and d["ca_validade"] < d["comprado_em"]:
        return "O CA já estava vencido na data da compra (NR-6, 6.9.2.1)"
    if nome == "treinamentos":
        if d["data"] > h:
            return "A data de conclusão não pode ser futura"
        meses = regras.TREINAMENTOS[d["curso"]]
        if meses:
            limite = regras.somar_meses(regras.ler_data(d["data"]), meses).isoformat()
            d["vencimento"] = min(d["vencimento"] or limite, limite)  # nunca passa do prazo da norma
    if nome == "entregas":
        epi = db().um("SELECT * FROM epis WHERE id=:i", i=d["epi_id"])
        if d["quantidade"] < 1:
            return "A quantidade precisa ser pelo menos 1"
        if epi["validade"] and epi["validade"] < d["data"]:
            return "EPI fora da validade do fabricante: não entregue"
        if d["orientado"] != "Sim":
            return "Oriente o funcionário antes da entrega (NR-6, 6.5.1 b)"
    if nome in ("incidentes", "exames", "entregas") and d["data"] > h:
        return "A data não pode ser futura"


def anexos_de(nome, i):
    return db().q("SELECT id, nome, tamanho, enviado_por, enviado_em FROM anexos WHERE modulo=:m AND registro_id=:r ORDER BY id",
                  m=nome, r=i)


def registrar_rotas(app):
    @app.before_request
    def antes():
        g.usuario = None
        if request.endpoint == "static":
            return
        if "uid" in session:
            u = db().um("SELECT * FROM usuarios WHERE id=:i AND ativo=1", i=session["uid"])
            if u and u["versao"] == session.get("v"):
                g.usuario = u
            else:  # senha trocada, conta desativada ou 2FA redefinida: a sessão cai
                session.clear()
        session.setdefault("csrf", secrets.token_hex(16))
        if request.method == "POST" and request.endpoint != "tarefa_alertas" and not secrets.compare_digest(
                request.form.get("csrf", "").encode(), session["csrf"].encode()):
            abort(400)  # formulário que não nasceu no SISOT
        if (g.usuario and app.config["EXIGIR_2FA"] and not g.usuario["totp_ativo"]
                and request.endpoint not in LIVRES | {"conta"}):
            flash("Ative a verificação em duas etapas para continuar.", "erro")
            return redirect(url_for("conta"))

    @app.teardown_appcontext
    def depois(erro):
        fechar(erro)

    @app.after_request
    def cabecalhos(r):
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "same-origin"
        r.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        r.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; form-action 'self'; "
                                                "frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        if app.config["PRODUCAO"]:
            r.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.endpoint != "static":
            r.headers["Cache-Control"] = "no-store"
        return r

    @app.context_processor
    def comuns():
        return dict(MODULOS=MODULOS, usuario=g.get("usuario"), csrf=session.get("csrf", ""), cfg=app.config)

    app.add_template_filter(br, "br")

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    @app.errorhandler(429)
    def erro(e):
        texto = {400: "Formulário expirado ou inválido. Volte, recarregue a página e tente de novo.",
                 403: "Acesso restrito. Seu perfil não permite esta ação.", 404: "Página não encontrada.",
                 413: "Arquivo grande demais (máximo 5 MB).", 429: "Muitas tentativas. Aguarde 15 minutos."}
        return render_template("erro.html", texto=texto[e.code]), e.code

    @app.route("/saude")
    def saude():
        db().val("SELECT 1")  # o Render usa esta rota para saber se o sistema e o banco estão vivos
        return {"situacao": "ok"}

    @app.route("/privacidade")
    def privacidade():
        return render_template("privacidade.html")

    # ---------- Painel ----------
    @app.route("/")
    @exige()
    def painel():
        b, ini = db(), f"{hoje().year}-01-01"
        hht = b.val("SELECT SUM(horas) FROM horas WHERE mes>=:i", i=ini) or 0
        graves = ["Acidente com afastamento", "Acidente fatal"]
        tf, tg = regras.taxas(b.val("SELECT COUNT(*) FROM incidentes WHERE data>=:i AND tipo IN :t", i=ini, t=graves) or 0,
                              b.val("SELECT SUM(dias) FROM incidentes WHERE data>=:i AND tipo IN :t", i=ini, t=graves) or 0, hht)
        num = {"Funcionários ativos": b.val("SELECT COUNT(*) FROM funcionarios WHERE situacao='Ativo'"),
               "PTs liberadas": b.val("SELECT COUNT(*) FROM permissoes WHERE situacao='Liberada'"),
               "Ações abertas": b.val("SELECT COUNT(*) FROM acoes WHERE situacao<>'Concluída'"),
               "Quase acidentes no ano": b.val("SELECT COUNT(*) FROM incidentes WHERE data>=:i AND tipo='Quase acidente'", i=ini),
               "Taxa de frequência": "sem horas" if tf is None else str(tf).replace(".", ","),
               "Taxa de gravidade": "sem horas" if tg is None else str(tg).replace(".", ",")}
        matriz = {}
        for r in b.q("SELECT probabilidade AS p, severidade AS s, COUNT(*) AS n FROM riscos GROUP BY probabilidade, severidade"):
            matriz[int(r["p"]), int(r["s"])] = r["n"]
        return render_template("painel.html", num=num, matriz=matriz, nivel=regras.nivel_risco,
                               alertas=alertas(g.usuario["perfil"] != "consulta"))

    # ---------- Módulos ----------
    def extra(nome, r):
        if nome == "riscos":
            return regras.nivel_risco(int(r["probabilidade"]), int(r["severidade"]))
        if nome == "permissoes":
            return r["situacao"]
        if nome == "incidentes" and r["tipo"] in regras.COM_CAT:
            return "CAT enviada" if r["cat_em"] else "CAT pendente"
        return ""

    @app.route("/m/<nome>")
    @exige()
    def lista(nome):
        m = pode_ver(nome)
        rf, busca = refs(m), request.args.get("busca", "").strip()[:100]
        textos = [c[0] for c in m["campos"] if c[2] in ("texto", "longo", "opcao")]
        filtro = (" WHERE " + " OR ".join(f"LOWER({c}) LIKE :b" for c in textos)) if busca and textos else ""
        p = {"b": f"%{busca.lower()}%"} if filtro else {}
        if request.args.get("formato") == "csv":
            linhas = db().q(f"SELECT * FROM {nome}{filtro} ORDER BY id DESC", **p)
            cab = ["Nº"] + [c[1] for c in m["campos"]] + ["Situação calculada"]
            return baixar_csv(nome, cab, [[r["id"]] + [rf[c[0]].get(r[c[0]], "") if c[2] == "ref" else br(r[c[0]])
                                                       for c in m["campos"]] + [extra(nome, r)] for r in linhas])
        total = db().val(f"SELECT COUNT(*) FROM {nome}{filtro}", **p)
        linhas = db().q(f"SELECT * FROM {nome}{filtro} ORDER BY id DESC LIMIT 300", **p)
        return render_template("lista.html", nome=nome, m=m, linhas=linhas, refs=rf, extra=extra, busca=busca, total=total)

    @app.route("/m/<nome>/novo", methods=["GET", "POST"])
    @app.route("/m/<nome>/<int:i>", methods=["GET", "POST"])
    @exige("admin", "tecnico")
    def formulario(nome, i=None):
        m = pode_ver(nome)
        atual = db().um(f"SELECT * FROM {nome} WHERE id=:i", i=i) if i else None
        if i and not atual:
            abort(404)
        travado = bool(i and (m.get("fixo") or (nome == "permissoes" and atual["situacao"] != "Rascunho")))
        valores = dict(atual) if atual else {}
        if request.method == "POST":
            if travado:
                abort(403)
            d, erros = ler_formulario(m)
            if not erros:
                e = regras_do_modulo(nome, d)
                erros = [e] if e else []
            if not erros and nome == "entregas":
                # Baixa o estoque só se houver saldo, na mesma transação da entrega
                if not db().ex("UPDATE epis SET estoque=estoque-:q WHERE id=:i AND estoque>=:q",
                               q=d["quantidade"], i=d["epi_id"]).rowcount:
                    erros = ["Estoque insuficiente"]
            if not erros:
                if i:
                    db().ex(f"UPDATE {nome} SET {', '.join(f'{c}=:{c}' for c in d)} WHERE id=:_id", **d, _id=i)
                    mudou = [c for c in d if atual[c] != d[c]]
                    if nome == "permissoes" and mudou:
                        db().ex("UPDATE permissoes SET checklist='' WHERE id=:i", i=i)  # mudou? confere de novo
                    auditar("ALTEROU", f"{nome} nº {i}: {', '.join(mudou) or 'nada'}")
                else:
                    i = db().inserir(nome, **d)
                    auditar("CRIOU", f"{nome} nº {i}")
                flash("Salvo.")
                return redirect(url_for("permissao", i=i) if nome == "permissoes" else url_for("lista", nome=nome))
            db().rollback()
            for e in erros:
                flash(e, "erro")
            valores = request.form
        return render_template("form.html", nome=nome, m=m, v=valores, refs=refs(m), i=i, travado=travado,
                               anexos=anexos_de(nome, i) if i else [])

    # ---------- Permissão de trabalho ----------
    @app.route("/pt/<int:i>", methods=["GET", "POST"])
    @exige()
    def permissao(i):
        pt = db().um("SELECT * FROM permissoes WHERE id=:i", i=i)
        if not pt:
            abort(404)
        itens = regras.CHECKLIST[pt["tipo"]]
        if request.method == "POST":
            if g.usuario["perfil"] == "consulta":
                auditar("ACESSO_NEGADO", request.path)
                abort(403)
            acao = request.form.get("acao")
            if pt["situacao"] == "Rascunho" and acao in ("salvar", "liberar"):
                marcados = [x for x in itens if x in request.form.getlist("item")]
                db().ex("UPDATE permissoes SET checklist=:c WHERE id=:i", c="|".join(marcados), i=i)
                if acao == "liberar":
                    pt = db().um("SELECT * FROM permissoes WHERE id=:i", i=i)
                    motivos = regras.bloqueios_pt(pt, treino_ok, aso_ok)
                    if motivos:
                        auditar("PT_BARRADA", f"PT nº {i}: {len(motivos)} motivo(s)")
                        for x in motivos:
                            flash(x, "erro")
                    else:
                        db().ex("UPDATE permissoes SET situacao='Liberada', liberada_por=:u WHERE id=:i",
                                u=g.usuario["login"], i=i)
                        auditar("PT_LIBERADA", f"PT nº {i}")
                        flash("PT liberada.")
                else:
                    auditar("PT_CHECKLIST", f"PT nº {i}")
                    flash("Checklist salvo.")
            elif acao in ("encerrar", "cancelar") and pt["situacao"] in ("Rascunho", "Liberada"):
                if acao == "encerrar" and pt["situacao"] != "Liberada":
                    abort(400)
                nova = "Encerrada" if acao == "encerrar" else "Cancelada"
                db().ex("UPDATE permissoes SET situacao=:s, encerrada_em=:e WHERE id=:i",
                        s=nova, e=agora().isoformat(timespec="minutes"), i=i)
                auditar("PT_" + nova.upper(), f"PT nº {i}")
                flash(f"PT {nova.lower()}.")
            else:
                abort(400)
            return redirect(url_for("permissao", i=i))
        return render_template("pt.html", pt=pt, itens=itens, feitos=(pt["checklist"] or "").split("|"),
                               refs=refs(MODULOS["permissoes"]), anexos=anexos_de("permissoes", i))

    # ---------- Normas e auditoria ----------
    @app.route("/normas", methods=["GET", "POST"])
    @exige()
    def normas():
        chaves = [f"{e[1]} | {e[2]}"[:400] for e in EXIGENCIAS]
        if request.method == "POST":
            n, s = request.form.get("n", ""), request.form.get("situacao")
            if g.usuario["perfil"] == "consulta":
                abort(403)
            if not n.isdigit() or int(n) >= len(chaves) or s not in ("Atende", "Parcial", "Não atende", "Não se aplica"):
                abort(400)
            db().upsert("conformidade", "norma", norma=chaves[int(n)], situacao=s,
                        atualizado_por=g.usuario["login"], atualizado_em=agora().isoformat())
            auditar("CONFORMIDADE", f"{EXIGENCIAS[int(n)][1]}: {s}")
            return redirect(url_for("normas") + f"#n{n}")
        sit = {r["norma"]: r["situacao"] for r in db().q("SELECT norma, situacao FROM conformidade")}
        return render_template("normas.html", exig=EXIGENCIAS, sit=[sit.get(c) for c in chaves])

    @app.route("/auditoria")
    @exige("admin")
    def auditoria():
        if request.args.get("formato") == "csv":
            todas = db().ex("SELECT quando, usuario, ip, evento, detalhe, hash FROM auditoria ORDER BY id").all()
            return baixar_csv("auditoria", ["Quando", "Usuário", "IP", "Evento", "Detalhe", "Hash"], todas)
        linhas = db().q("SELECT * FROM auditoria ORDER BY id DESC LIMIT 300")
        return render_template("auditoria.html", linhas=linhas, integra=auditoria_integra())


if __name__ == "__main__":
    # Só neste computador (127.0.0.1) e sem modo debug. Na internet, quem roda é o gunicorn.
    criar_app().run(host="127.0.0.1", port=5000)
