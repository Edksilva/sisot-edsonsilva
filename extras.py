"""Anexos, alertas por e-mail, cópia de segurança e exportação de dados (LGPD)."""
import hashlib
import hmac
import io
import re
import zipfile
from flask import Response, abort, current_app, flash, g, redirect, request, url_for
from werkzeug.utils import secure_filename
from acesso import br, exige, pode_ver, texto_csv
from banco import alertas, auditar, db, meta
from correio import enviar
from modulos import MODULOS
from regras import agora, hoje

LIMITE = 5 * 1024 * 1024
# O tipo é conferido pelos primeiros bytes do arquivo, não pelo nome (que pode mentir)
ASSINATURAS = [(b"%PDF-", "application/pdf", ".pdf"), (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
               (b"\xff\xd8\xff", "image/jpeg", ".jpg")]


def detectar(dados):
    for inicio, tipo, ext in ASSINATURAS:
        if dados.startswith(inicio):
            return tipo, ext
    return None, None


def voltar(nome, rid):
    return redirect(url_for("permissao", i=rid) if nome == "permissoes" else url_for("formulario", nome=nome, i=rid))


def registrar(app):
    @app.post("/anexos/<nome>/<int:rid>")
    @exige("admin", "tecnico")
    def anexar(nome, rid):
        pode_ver(nome)
        if not db().um(f"SELECT id FROM {nome} WHERE id=:i", i=rid):
            abort(404)
        arq = request.files.get("arquivo")
        dados = arq.read(LIMITE + 1) if arq else b""
        tipo, ext = detectar(dados)
        usado = db().val("SELECT COALESCE(SUM(tamanho), 0) FROM anexos") or 0
        if not dados:
            flash("Escolha um arquivo.", "erro")
        elif len(dados) > LIMITE:
            flash("Arquivo grande demais (máximo 5 MB).", "erro")
        elif not tipo:
            flash("Envie somente PDF, JPG ou PNG.", "erro")
        elif usado + len(dados) > current_app.config["COTA_ANEXOS_MB"] * 1024 * 1024:
            flash("Espaço para anexos esgotado. Avise o administrador.", "erro")
        else:
            base = secure_filename(arq.filename or "").rsplit(".", 1)[0][:80] or "arquivo"
            db().inserir("anexos", modulo=nome, registro_id=rid, nome=base + ext, tipo=tipo, tamanho=len(dados),
                         sha256=hashlib.sha256(dados).hexdigest(), conteudo=dados,
                         enviado_por=g.usuario["login"], enviado_em=agora().isoformat())
            auditar("ANEXOU", f"{nome} nº {rid}: {base + ext}")
            flash("Arquivo anexado.")
        return voltar(nome, rid)

    @app.get("/anexos/<int:aid>")
    @exige()
    def baixar_anexo(aid):
        a = db().um("SELECT * FROM anexos WHERE id=:i", i=aid)
        if not a:
            abort(404)
        pode_ver(a["modulo"])
        auditar("BAIXOU_ANEXO", f"{a['modulo']} nº {a['registro_id']}: {a['nome']}")
        return Response(bytes(a["conteudo"]), mimetype=a["tipo"],
                        headers={"Content-Disposition": f'attachment; filename="{a["nome"]}"'})

    @app.post("/anexos/<int:aid>/excluir")
    @exige("admin")
    def excluir_anexo(aid):
        a = db().um("SELECT id, modulo, registro_id, nome FROM anexos WHERE id=:i", i=aid)
        if not a:
            abort(404)
        db().ex("DELETE FROM anexos WHERE id=:i", i=aid)
        auditar("EXCLUIU_ANEXO", f"{a['modulo']} nº {a['registro_id']}: {a['nome']}")
        flash("Anexo excluído.")
        return voltar(a["modulo"], a["registro_id"])

    @app.post("/tarefas/alertas")
    def tarefa_alertas():
        """Chamada uma vez por dia pelo GitHub Actions. Protegida por token, não por login."""
        token = current_app.config["TAREFA_TOKEN"]
        enviado = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if not token:
            abort(404)
        if not hmac.compare_digest(enviado.encode(), token.encode()):
            abort(403)
        h = hoje().isoformat()
        if db().val("SELECT ultima FROM tarefas WHERE nome='alertas'") == h and not request.args.get("forcar"):
            return {"situacao": "já enviado hoje"}
        lista, n = alertas(True), 0
        if lista:
            texto = "\n".join(f"- {'URGENTE' if gr == 1 else 'Atenção'}: {t}" for gr, t, _, _ in lista)
            for u in db().q("SELECT * FROM usuarios WHERE ativo=1 AND perfil IN ('admin','tecnico')"):
                n += enviar(u["email"], f"{len(lista)} pendência(s) de SST",
                            f"Olá, {u['nome']}.\n\nPendências de hoje no SISOT:\n\n{texto}\n\nAcesse: {current_app.config['URL_BASE']}")
        db().upsert("tarefas", "nome", nome="alertas", ultima=h)
        auditar("ALERTAS_ENVIADOS", f"{len(lista)} pendência(s), {n} e-mail(s)", "tarefa")
        return {"situacao": "ok", "pendencias": len(lista), "emails": n}

    @app.get("/backup")
    @exige("admin")
    def backup():
        """Cópia dos dados em CSV. Não leva senhas nem o conteúdo dos anexos."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for t in list(MODULOS) + ["conformidade", "auditoria", "anexos", "usuarios"]:
                cols = [c.name for c in meta.tables[t].c
                        if c.name not in ("conteudo", "senha", "totp_segredo", "recuperacao")]
                linhas = db().ex(f"SELECT {', '.join(cols)} FROM {t} ORDER BY 1").all()
                z.writestr(f"{t}.csv", texto_csv(cols, linhas))
        auditar("BACKUP_BAIXADO")
        return Response(buf.getvalue(), mimetype="application/zip",
                        headers={"Content-Disposition": f"attachment; filename=sisot-backup-{hoje()}.zip"})

    @app.get("/funcionarios/<int:fid>/dados")
    @exige("admin")
    def dados_funcionario(fid):
        """LGPD, art. 18: entregar ao titular uma cópia dos dados dele."""
        f = db().um("SELECT * FROM funcionarios WHERE id=:i", i=fid)
        if not f:
            abort(404)
        linhas = [["Cadastro", k, v] for k, v in f.items()]
        for t in ("entregas", "treinamentos", "exames", "incidentes"):
            for r in db().q(f"SELECT * FROM {t} WHERE funcionario_id=:i ORDER BY id", i=fid):
                linhas += [[f"{MODULOS[t]['titulo']} nº {r['id']}", k, br(v)] for k, v in r.items() if k != "funcionario_id"]
        for r in db().q("SELECT * FROM permissoes WHERE executante_id=:i OR acompanhante_id=:i ORDER BY id", i=fid):
            linhas += [[f"Permissão nº {r['id']}", k, br(v)] for k in ("tipo", "local", "inicio", "fim", "situacao") for v in [r[k]]]
        auditar("EXPORTOU_DADOS_TITULAR", f"funcionário nº {fid}")
        nome = re.sub(r"[^a-z0-9]+", "-", f["nome"].lower()).strip("-")[:40]
        return Response(texto_csv(["Registro", "Campo", "Valor"], linhas), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=dados-{nome}.csv"})
