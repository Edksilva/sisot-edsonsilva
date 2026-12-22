"""Login, verificação em duas etapas (2FA), recuperação de senha e usuários."""
import hmac
import re
import secrets
import time
from datetime import timedelta
import pyotp
import qrcode
import qrcode.image.svg
from flask import abort, current_app, flash, g, redirect, render_template, request, session, url_for
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
from acesso import exige
from banco import auditar, db
from correio import enviar
from regras import agora

PERFIS = ["admin", "tecnico", "consulta"]
LOGIN_VALIDO = re.compile(r"[a-z0-9._-]{3,50}")
EMAIL_VALIDO = re.compile(r"[^@\s]{1,64}@[^@\s]{1,190}\.[a-z]{2,}", re.I)
PREVISIVEIS = {"1234567890", "0123456789", "senha12345", "senha123456", "qwertyuiop", "password123",
               "sisot12345", "abcdefghij", "1q2w3e4r5t", "mudar12345"}
SENHA_FALSA = generate_password_hash("apenas-para-gastar-o-mesmo-tempo")
VALIDADE_LINK = {"redefinir": 30 * 60, "convite": 48 * 3600}  # segundos


def validar_senha(s, login=""):
    if len(s) < 10 or len(s) > 128:
        return "A senha precisa ter de 10 a 128 caracteres"
    if s.lower() in PREVISIVEIS or (login and login in s.lower()) or len(set(s)) < 5:
        return "Escolha uma senha menos previsível (sem o usuário e sem sequências comuns)"


# ---------- Bloqueio por tentativas ----------
def bloqueado(chave):
    f = db().um("SELECT * FROM falhas WHERE chave=:c", c=chave)
    return bool(f and f["bloqueado_ate"] and f["bloqueado_ate"] > agora().isoformat())


def falhou(chave, limite):
    f = db().um("SELECT * FROM falhas WHERE chave=:c", c=chave)
    total = (f["total"] if f and not f["bloqueado_ate"] else 0) + 1
    ate = (agora() + timedelta(minutes=15)).isoformat() if total >= limite else None
    db().upsert("falhas", "chave", chave=chave, total=total, bloqueado_ate=ate)
    return ate


def limpar(chave):
    db().ex("DELETE FROM falhas WHERE chave=:c", c=chave)


def ip():
    return "ip:" + (request.remote_addr or "-")


# ---------- 2FA ----------
def confere_totp(segredo, codigo, ultimo=0):
    """Devolve o 'passo' de 30 s do código certo, ou None. Um código já usado não vale de novo."""
    codigo = re.sub(r"\s", "", codigo or "")
    if not segredo or not re.fullmatch(r"\d{6}", codigo):
        return None
    totp, t = pyotp.TOTP(segredo), time.time()
    for d in (-30, 0, 30):  # aceita o relógio do celular um pouco adiantado ou atrasado
        passo = int((t + d) // 30)
        if passo > (ultimo or 0) and hmac.compare_digest(totp.at(t + d), codigo):
            return passo


def _hash_codigo(c):
    return hmac.new(current_app.secret_key.encode(), c.strip().lower().encode(), "sha256").hexdigest()


def novos_codigos(uid):
    codigos = [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}" for _ in range(8)]
    db().ex("UPDATE usuarios SET recuperacao=:r WHERE id=:i", r=" ".join(map(_hash_codigo, codigos)), i=uid)
    return codigos


def usa_codigo(u, c):
    lista = (u["recuperacao"] or "").split()
    h = _hash_codigo(c or "")
    if h in lista:
        lista.remove(h)
        db().ex("UPDATE usuarios SET recuperacao=:r WHERE id=:i", r=" ".join(lista), i=u["id"])
        return True
    return False


def qr_svg(uri):
    svg = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8).to_string(encoding="unicode")
    return svg[svg.index("<svg"):]


# ---------- Links de senha ----------
def link_senha(u, tipo):
    tok = URLSafeTimedSerializer(current_app.secret_key, salt=tipo).dumps({"u": u["id"], "v": u["versao"]})
    return f"{current_app.config['URL_BASE']}{url_for('definir_senha', tipo=tipo, token=tok)}"


def enviar_link(u, tipo):
    if tipo == "convite":
        texto = (f"Olá, {u['nome']}.\n\nVocê recebeu acesso ao SISOT de {current_app.config['EMPRESA']}.\n"
                 f"Usuário: {u['login']}\nDefina sua senha em até 48 horas:\n{link_senha(u, tipo)}")
        return enviar(u["email"], "Seu acesso ao SISOT", texto)
    texto = (f"Olá, {u['nome']}.\n\nRecebemos um pedido para redefinir sua senha. O link vale 30 minutos:\n"
             f"{link_senha(u, tipo)}\n\nSe não foi você, ignore esta mensagem e avise o administrador.")
    return enviar(u["email"], "Redefinição de senha", texto)


def registrar(app):
    def iniciar_sessao(u):
        session.clear()
        session.permanent = True
        session.update(uid=u["id"], login=u["login"], v=u["versao"], csrf=secrets.token_hex(16))
        auditar("LOGIN_OK")
        return redirect(url_for("painel"))

    @app.route("/primeiro-acesso", methods=["GET", "POST"])
    def primeiro_acesso():
        if db().val("SELECT COUNT(*) FROM usuarios"):
            return redirect(url_for("entrar"))
        chave = current_app.config["CHAVE_PRIMEIRO_ACESSO"]
        if request.method == "POST":
            f = request.form
            login, senha = f.get("login", "").strip().lower(), f.get("senha", "")
            if bloqueado(ip()):
                abort(429)
            erro = None
            if chave and not hmac.compare_digest(f.get("chave", "").encode(), chave.encode()):
                falhou(ip(), 10)
                db().commit()
                erro = "Chave de primeiro acesso incorreta"
            elif not LOGIN_VALIDO.fullmatch(login):
                erro = "Usuário: 3 a 50 letras minúsculas, números, ponto, hífen ou sublinhado"
            elif not EMAIL_VALIDO.fullmatch(f.get("email", "").strip()):
                erro = "Informe um e-mail válido"
            else:
                erro = validar_senha(senha, login)
            if not erro:
                db().inserir("usuarios", login=login, nome=f.get("nome", "").strip()[:100] or login,
                             email=f["email"].strip(), senha=generate_password_hash(senha), perfil="admin",
                             criado_em=agora().isoformat())
                auditar("USUARIO_CRIADO", f"{login} (admin, primeiro acesso)", login)
                flash("Administrador criado. Agora entre.")
                return redirect(url_for("entrar"))
            flash(erro, "erro")
        return render_template("entrar.html", modo="primeiro", pede_chave=bool(chave))

    @app.route("/entrar", methods=["GET", "POST"])
    def entrar():
        if not db().val("SELECT COUNT(*) FROM usuarios"):
            return redirect(url_for("primeiro_acesso"))
        if request.method == "POST":
            login = request.form.get("login", "").strip().lower()[:50]
            if bloqueado("u:" + login) or bloqueado(ip()):
                auditar("LOGIN_BLOQUEADO", "tentativa durante o bloqueio", login)
                flash("Muitas tentativas. Aguarde 15 minutos.", "erro")
                return render_template("entrar.html", modo="login"), 429
            u = db().um("SELECT * FROM usuarios WHERE login=:l AND ativo=1", l=login)
            if u and check_password_hash(u["senha"], request.form.get("senha", "")):
                limpar("u:" + login)
                if u["totp_ativo"]:
                    session.clear()
                    session.update(pre=u["id"], pre_ate=(agora() + timedelta(minutes=5)).isoformat(),
                                   csrf=secrets.token_hex(16))
                    db().commit()
                    return redirect(url_for("entrar_codigo"))
                return iniciar_sessao(u)
            if not u:
                check_password_hash(SENHA_FALSA, "x")  # mesmo tempo de resposta: não revela se o usuário existe
            falhou(ip(), 20)
            ate = falhou("u:" + login, 5)
            auditar("LOGIN_BLOQUEADO" if ate else "LOGIN_FALHOU", "senha incorreta ou usuário inexistente", login)
            flash("Usuário ou senha incorretos.", "erro")
        return render_template("entrar.html", modo="login")

    @app.route("/entrar/codigo", methods=["GET", "POST"])
    def entrar_codigo():
        if not session.get("pre") or session.get("pre_ate", "") < agora().isoformat():
            session.clear()
            flash("Entre de novo.", "erro")
            return redirect(url_for("entrar"))
        u = db().um("SELECT * FROM usuarios WHERE id=:i AND ativo=1", i=session["pre"])
        if not u:
            abort(403)
        if request.method == "POST":
            chave = "u:" + u["login"]
            if bloqueado(chave):
                session.clear()
                flash("Muitas tentativas. Aguarde 15 minutos.", "erro")
                return redirect(url_for("entrar"))
            codigo = request.form.get("codigo", "")
            passo = confere_totp(u["totp_segredo"], codigo, u["totp_ultimo"])
            if passo:
                db().ex("UPDATE usuarios SET totp_ultimo=:p WHERE id=:i", p=passo, i=u["id"])
            if passo or usa_codigo(u, codigo):
                if not passo:
                    auditar("CODIGO_RECUPERACAO_USADO", u["login"], u["login"])
                limpar(chave)
                return iniciar_sessao(u)
            falhou(chave, 5)
            auditar("2FA_FALHOU", "", u["login"])
            flash("Código incorreto.", "erro")
        return render_template("entrar.html", modo="codigo")

    @app.post("/sair")
    def sair():
        if g.usuario:
            auditar("SAIU")
        session.clear()
        return redirect(url_for("entrar"))

    @app.route("/esqueci", methods=["GET", "POST"])
    def esqueci():
        if request.method == "POST":
            if bloqueado("rec:" + ip()):
                abort(429)
            falhou("rec:" + ip(), 5)  # no máximo 5 pedidos a cada 15 minutos por endereço
            v = request.form.get("login", "").strip().lower()[:200]
            u = db().um("SELECT * FROM usuarios WHERE ativo=1 AND (login=:v OR LOWER(email)=:v)", v=v)
            if u:
                enviar_link(u, "redefinir")
                auditar("SENHA_LINK_PEDIDO", "", u["login"])
            else:
                db().commit()
            flash("Se o usuário existir, enviamos um link para o e-mail cadastrado. Confira também o spam.")
            return redirect(url_for("entrar"))
        return render_template("entrar.html", modo="esqueci")

    @app.route("/definir-senha/<tipo>/<token>", methods=["GET", "POST"])
    def definir_senha(tipo, token):
        if tipo not in VALIDADE_LINK:
            abort(404)
        try:
            d = URLSafeTimedSerializer(current_app.secret_key, salt=tipo).loads(token, max_age=VALIDADE_LINK[tipo])
        except BadSignature:
            d = {}
        u = db().um("SELECT * FROM usuarios WHERE id=:i AND ativo=1", i=d.get("u", 0))
        if not u or u["versao"] != d.get("v"):
            flash("Link inválido, já usado ou vencido. Peça outro.", "erro")
            return redirect(url_for("esqueci"))
        if request.method == "POST":
            nova = request.form.get("senha", "")
            erro = "As senhas não conferem" if nova != request.form.get("confirma") else validar_senha(nova, u["login"])
            if not erro:
                db().ex("UPDATE usuarios SET senha=:s, versao=versao+1 WHERE id=:i", s=generate_password_hash(nova), i=u["id"])
                limpar("u:" + u["login"])
                auditar("SENHA_DEFINIDA", f"por link ({tipo})", u["login"])
                if tipo == "redefinir":
                    enviar(u["email"], "Sua senha foi alterada", "Sua senha do SISOT foi alterada. Se não foi você, avise o administrador.")
                session.clear()
                flash("Senha definida. Agora entre.")
                return redirect(url_for("entrar"))
            flash(erro, "erro")
        return render_template("entrar.html", modo="definir", login=u["login"])

    @app.route("/conta", methods=["GET", "POST"])
    @exige()
    def conta():
        u = g.usuario
        if request.method == "POST":
            acao, f = request.form.get("acao"), request.form
            senha_ok = check_password_hash(u["senha"], f.get("atual", ""))
            if acao == "senha":
                erro = ("Senha atual incorreta" if not senha_ok else "As senhas não conferem"
                        if f.get("senha") != f.get("confirma") else validar_senha(f.get("senha", ""), u["login"]))
                if not erro:
                    db().ex("UPDATE usuarios SET senha=:s, versao=versao+1 WHERE id=:i", s=generate_password_hash(f["senha"]), i=u["id"])
                    session["v"] = u["versao"] + 1  # as outras sessões abertas desta conta caem
                    auditar("SENHA_ALTERADA")
                    enviar(u["email"], "Sua senha foi alterada", "Sua senha do SISOT foi alterada. Se não foi você, avise o administrador.")
                    flash("Senha alterada. Outras sessões abertas foram encerradas.")
                else:
                    flash(erro, "erro")
            elif acao == "ativar_2fa" and not u["totp_ativo"]:
                segredo = session.get("novo_totp")
                passo = confere_totp(segredo, f.get("codigo"))
                if passo:
                    db().ex("UPDATE usuarios SET totp_segredo=:s, totp_ativo=1, totp_ultimo=:p WHERE id=:i",
                            s=segredo, p=passo, i=u["id"])
                    codigos = novos_codigos(u["id"])
                    session.pop("novo_totp")
                    auditar("2FA_ATIVADA")
                    return render_template("codigos.html", codigos=codigos)
                flash("Código incorreto. Confira se o horário do celular está automático.", "erro")
            elif acao == "novos_codigos" and u["totp_ativo"]:
                if not senha_ok:
                    flash("Senha atual incorreta", "erro")
                else:
                    codigos = novos_codigos(u["id"])
                    auditar("2FA_NOVOS_CODIGOS")
                    return render_template("codigos.html", codigos=codigos)
            elif acao == "desativar_2fa" and u["totp_ativo"] and not current_app.config["EXIGIR_2FA"]:
                if senha_ok and confere_totp(u["totp_segredo"], f.get("codigo"), u["totp_ultimo"]):
                    db().ex("UPDATE usuarios SET totp_ativo=0, totp_segredo=NULL, recuperacao='' WHERE id=:i", i=u["id"])
                    auditar("2FA_DESATIVADA")
                    flash("Verificação em duas etapas desativada.")
                else:
                    flash("Senha ou código incorreto.", "erro")
            else:
                abort(400)
            return redirect(url_for("conta"))
        qr = segredo = None
        if not u["totp_ativo"]:
            segredo = session.setdefault("novo_totp", pyotp.random_base32())
            qr = qr_svg(pyotp.TOTP(segredo).provisioning_uri(name=u["login"], issuer_name="SISOT"))
        return render_template("conta.html", qr=qr, segredo=segredo)

    @app.route("/usuarios", methods=["GET", "POST"])
    @exige("admin")
    def usuarios():
        if request.method == "POST":
            f, acao = request.form, request.form.get("acao")
            if acao == "criar":
                login, email = f.get("login", "").strip().lower(), f.get("email", "").strip()
                erro = ("Usuário: 3 a 50 letras minúsculas, números, ponto, hífen ou sublinhado"
                        if not LOGIN_VALIDO.fullmatch(login) else "Informe um e-mail válido"
                        if not EMAIL_VALIDO.fullmatch(email) else "Perfil inválido" if f.get("perfil") not in PERFIS else None)
                if not erro:
                    try:
                        i = db().inserir("usuarios", login=login, nome=f.get("nome", "").strip()[:100] or login, email=email,
                                         senha=generate_password_hash(secrets.token_urlsafe(32)), perfil=f["perfil"],
                                         criado_em=agora().isoformat())
                    except IntegrityError:
                        db().rollback()
                        erro = "Esse usuário já existe"
                if erro:
                    flash(erro, "erro")
                else:
                    novo = db().um("SELECT * FROM usuarios WHERE id=:i", i=i)
                    auditar("USUARIO_CRIADO", f"{login} ({f['perfil']})")
                    enviado = enviar_link(novo, "convite")
                    flash("Usuário criado. " + ("Convite enviado por e-mail." if enviado else
                                                "E-mail não configurado: o link de convite está no terminal do servidor."))
                return redirect(url_for("usuarios"))
            alvo = db().um("SELECT * FROM usuarios WHERE id=:i", i=int(f.get("id", "0") or 0))
            if not alvo:
                abort(404)
            if alvo["id"] == g.usuario["id"] and acao in ("alternar", "reset2fa"):
                flash("Use a tela Minha conta para a sua própria conta.", "erro")
            elif acao == "alternar":
                db().ex("UPDATE usuarios SET ativo=1-ativo, versao=versao+1 WHERE id=:i", i=alvo["id"])
                auditar("USUARIO_" + ("DESATIVADO" if alvo["ativo"] else "ATIVADO"), alvo["login"])
            elif acao == "reset2fa":
                db().ex("""UPDATE usuarios SET totp_ativo=0, totp_segredo=NULL, recuperacao='', versao=versao+1
                           WHERE id=:i""", i=alvo["id"])
                auditar("2FA_REDEFINIDA_PELO_ADMIN", alvo["login"])
                flash(f"Duas etapas de {alvo['login']} redefinidas. A pessoa vai configurar de novo no próximo acesso.")
            elif acao == "link":
                enviado = enviar_link(alvo, "redefinir")
                auditar("SENHA_LINK_ENVIADO", alvo["login"])
                flash("Link enviado." if enviado else "E-mail não configurado: o link está no terminal do servidor.")
            else:
                abort(400)
            return redirect(url_for("usuarios"))
        return render_template("usuarios.html", perfis=PERFIS,
                               lista=db().q("SELECT id, login, nome, email, perfil, ativo, totp_ativo FROM usuarios ORDER BY login"))
