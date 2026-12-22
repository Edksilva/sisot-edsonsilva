"""Controle de acesso e funções usadas por várias telas."""
import csv
import io
from datetime import date, datetime
from functools import wraps
from flask import Response, abort, g, redirect, request, url_for
from banco import auditar, db
from modulos import MODULOS, NOME_REF


def exige(*perfis):
    """Protege a rota: precisa estar logado e, se informado, ter um dos perfis."""
    def deco(f):
        @wraps(f)
        def dentro(*a, **k):
            if not g.usuario:
                return redirect(url_for("entrar"))
            if perfis and g.usuario["perfil"] not in perfis:
                auditar("ACESSO_NEGADO", request.path)
                abort(403)
            return f(*a, **k)
        return dentro
    return deco


def pode_ver(nome):
    if nome not in MODULOS:
        abort(404)
    if MODULOS[nome].get("sigiloso") and g.usuario["perfil"] == "consulta":
        auditar("ACESSO_NEGADO", nome)
        abort(403)
    return MODULOS[nome]


def br(v):
    try:
        return f"{datetime.fromisoformat(v):%d/%m/%Y %H:%M}" if "T" in v else f"{date.fromisoformat(v):%d/%m/%Y}"
    except (ValueError, TypeError):
        return "" if v is None else v


def rotulos_ref(tabela):
    campo = NOME_REF[tabela]
    return {r["id"]: f"{r[campo]} (nº {r['id']})" for r in db().q(f"SELECT id, {campo} FROM {tabela} ORDER BY {campo}")}


def refs(modulo):
    return {c: rotulos_ref(op) for c, _, t, _, op in modulo["campos"] if t == "ref"}


def csv_seguro(v):
    """Evita que o Excel execute um texto como fórmula."""
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def texto_csv(cab, linhas):
    s = io.StringIO()
    w = csv.writer(s, delimiter=";")
    w.writerow(cab)
    w.writerows([csv_seguro(v) for v in l] for l in linhas)
    return "\ufeff" + s.getvalue()


def baixar_csv(nome, cab, linhas):
    auditar("EXPORTOU", nome)
    return Response(texto_csv(cab, linhas), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={nome}.csv"})
