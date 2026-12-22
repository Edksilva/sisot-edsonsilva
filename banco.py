"""Banco de dados (SQLite no computador, PostgreSQL na internet), auditoria e alertas."""
import hashlib
import json
import logging
from datetime import timedelta
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as insert_pg
from sqlalchemy.dialects.sqlite import insert as insert_sqlite
from flask import current_app, g, request, session
from modulos import MODULOS
from regras import COM_CAT, agora, hoje, ler_data, nivel_risco, prazo_cat, prazo_esocial_dia15, somar_meses

log = logging.getLogger("sisot")
meta = sa.MetaData()
TIPOS = {"int": sa.Integer, "num": sa.Float, "ref": sa.Integer}

# As tabelas dos módulos nascem da descrição em modulos.py
for _nome, _m in MODULOS.items():
    _cols = [sa.Column("id", sa.Integer, primary_key=True)]
    for _c, _, _tipo, _obr, _op in _m["campos"]:
        _extra = [sa.ForeignKey(f"{_op}.id")] if _tipo == "ref" else []
        _cols.append(sa.Column(_c, TIPOS.get(_tipo, sa.Text), *_extra, nullable=not _obr))
    if _nome == "permissoes":
        _cols += [sa.Column("checklist", sa.Text, server_default=""), sa.Column("situacao", sa.Text, server_default="Rascunho"),
                  sa.Column("liberada_por", sa.Text), sa.Column("encerrada_em", sa.Text)]
    sa.Table(_nome, meta, *_cols)

sa.Table("usuarios", meta, sa.Column("id", sa.Integer, primary_key=True),
         sa.Column("login", sa.String(50), unique=True, nullable=False), sa.Column("nome", sa.Text, nullable=False),
         sa.Column("email", sa.Text, nullable=False), sa.Column("senha", sa.Text, nullable=False),
         sa.Column("perfil", sa.Text, nullable=False), sa.Column("ativo", sa.Integer, nullable=False, server_default="1"),
         sa.Column("totp_segredo", sa.Text), sa.Column("totp_ativo", sa.Integer, nullable=False, server_default="0"),
         sa.Column("totp_ultimo", sa.Integer, nullable=False, server_default="0"),
         sa.Column("recuperacao", sa.Text, nullable=False, server_default=""),
         sa.Column("versao", sa.Integer, nullable=False, server_default="1"), sa.Column("criado_em", sa.Text))
sa.Table("falhas", meta, sa.Column("chave", sa.String(120), primary_key=True), sa.Column("total", sa.Integer),
         sa.Column("bloqueado_ate", sa.Text))
sa.Table("conformidade", meta, sa.Column("norma", sa.String(400), primary_key=True), sa.Column("situacao", sa.Text),
         sa.Column("atualizado_por", sa.Text), sa.Column("atualizado_em", sa.Text))
sa.Table("tarefas", meta, sa.Column("nome", sa.String(50), primary_key=True), sa.Column("ultima", sa.Text))
sa.Table("auditoria", meta, sa.Column("id", sa.Integer, primary_key=True), sa.Column("quando", sa.Text),
         sa.Column("usuario", sa.Text), sa.Column("ip", sa.Text), sa.Column("evento", sa.Text),
         sa.Column("detalhe", sa.Text), sa.Column("hash", sa.Text))
sa.Table("anexos", meta, sa.Column("id", sa.Integer, primary_key=True), sa.Column("modulo", sa.String(30), index=True),
         sa.Column("registro_id", sa.Integer, index=True), sa.Column("nome", sa.Text), sa.Column("tipo", sa.Text),
         sa.Column("tamanho", sa.Integer), sa.Column("sha256", sa.Text), sa.Column("conteudo", sa.LargeBinary),
         sa.Column("enviado_por", sa.Text), sa.Column("enviado_em", sa.Text))


def criar_motor(url):
    for velho in ("postgres://", "postgresql://"):
        if url.startswith(velho):
            url = "postgresql+psycopg://" + url[len(velho):]
    if url.startswith("sqlite"):
        motor = sa.create_engine(url, connect_args={"check_same_thread": False})

        @sa.event.listens_for(motor, "connect")
        def _fk(con, _):
            con.execute("PRAGMA foreign_keys=ON")
        return motor
    # O Neon desliga quando ninguém usa: pre_ping testa a conexão antes de usar
    return sa.create_engine(url, pool_pre_ping=True, pool_recycle=280, pool_size=3, max_overflow=2)


class Banco:
    """Atalhos para consultas SQL com parâmetros nomeados (:nome). Nunca monte SQL com texto do usuário."""

    def __init__(self, con):
        self.c = con

    def _sql(self, sql, p):
        t = sa.text(sql)
        listas = [k for k, v in p.items() if isinstance(v, (list, tuple))]
        return t.bindparams(*[sa.bindparam(k, expanding=True) for k in listas]) if listas else t

    def ex(self, sql, **p):
        return self.c.execute(self._sql(sql, p), p)

    def q(self, sql, **p):
        return self.ex(sql, **p).mappings().all()

    def um(self, sql, **p):
        return self.ex(sql, **p).mappings().first()

    def val(self, sql, **p):
        return self.ex(sql, **p).scalar()

    def inserir(self, tabela, **d):
        t = meta.tables[tabela]
        return self.c.execute(t.insert().values(**d).returning(t.c.id)).scalar()

    def upsert(self, tabela, coluna_chave, **d):
        t = meta.tables[tabela]
        ins = (insert_pg if self.c.dialect.name == "postgresql" else insert_sqlite)(t).values(**d)
        self.c.execute(ins.on_conflict_do_update(index_elements=[coluna_chave], set_={k: v for k, v in d.items() if k != coluna_chave}))

    def commit(self):
        self.c.commit()

    def rollback(self):
        self.c.rollback()


def db():
    if "db" not in g:
        g.db = Banco(current_app.extensions["motor"].connect())
    return g.db


def fechar(erro=None):
    b = g.pop("db", None)
    if b:
        if erro:
            b.rollback()
        b.c.close()


def _hash(anterior, *dados):
    return hashlib.sha256(json.dumps([anterior, *dados], ensure_ascii=False).encode()).hexdigest()


def auditar(evento, detalhe="", usuario=None):
    """Grava quem fez o quê e confirma a transação. Cada linha leva o hash da anterior."""
    b = db()
    if b.c.dialect.name == "postgresql":
        b.ex("SELECT pg_advisory_xact_lock(7311)")  # dois acessos ao mesmo tempo não quebram a corrente
    anterior = b.val("SELECT hash FROM auditoria ORDER BY id DESC LIMIT 1") or ""
    linha = dict(quando=agora().isoformat(), usuario=usuario or session.get("login", "-"),
                 ip=(request.remote_addr or "-") if request else "-", evento=evento, detalhe=detalhe[:500])
    b.inserir("auditoria", **linha, hash=_hash(anterior, *linha.values()))
    b.commit()
    log.info(json.dumps({"sisot_evento": linha}, ensure_ascii=False))  # vai para os logs do servidor (formato SIEM)


def auditoria_integra():
    ant = ""
    for r in db().q("SELECT * FROM auditoria ORDER BY id"):
        if r["hash"] != _hash(ant, r["quando"], r["usuario"], r["ip"], r["evento"], r["detalhe"]):
            return False
        ant = r["hash"]
    return True


def treino_ok(func_id, cursos, ate):
    return db().um("""SELECT 1 AS ok FROM treinamentos WHERE funcionario_id=:f AND curso IN :c AND data<=:h
                      AND (vencimento IS NULL OR vencimento>=:ate)""",
                   f=func_id, c=list(cursos), h=hoje().isoformat(), ate=ate) is not None


def aso_ok(func_id, ate):
    r = db().um("SELECT * FROM exames WHERE funcionario_id=:f ORDER BY data DESC, id DESC LIMIT 1", f=func_id)
    return bool(r and r["resultado"] == "Apto" and r["tipo"] != "Demissional" and r["proximo"] and r["proximo"] >= ate)


def alertas(ve_saude=True):
    """Lista (gravidade, texto, módulo, id). Gravidade 1 = urgente, 2 = atenção."""
    b, h = db(), hoje()
    hs, em30, a = h.isoformat(), (h + timedelta(days=30)).isoformat(), []

    def vence(d, texto, modulo, i):
        if d and d <= em30:
            venc = d < hs
            a.append((1 if venc else 2, f"{texto} {'venceu' if venc else 'vence'} em {ler_data(d):%d/%m/%Y}", modulo, i))

    ultimo = {}  # só o treinamento mais recente de cada curso de cada pessoa ativa
    for r in b.q("""SELECT t.id, t.funcionario_id AS f, t.curso, t.vencimento, fu.nome FROM treinamentos t
                    JOIN funcionarios fu ON fu.id=t.funcionario_id WHERE fu.situacao='Ativo'"""):
        v, k = r["vencimento"] or "9999-12-31", (r["f"], r["curso"])
        if k not in ultimo or v > ultimo[k][0]:
            ultimo[k] = (v, r)
    for v, r in ultimo.values():
        if r["vencimento"]:
            vence(v, f"{r['curso']} de {r['nome']}", "treinamentos", r["id"])
    if ve_saude:
        ult = {}
        for r in b.q("""SELECT e.id, e.funcionario_id AS f, e.proximo, fu.nome FROM exames e
                        JOIN funcionarios fu ON fu.id=e.funcionario_id WHERE fu.situacao='Ativo' ORDER BY e.data, e.id"""):
            ult[r["f"]] = r
        for r in ult.values():
            vence(r["proximo"], f"Exame de {r['nome']}", "exames", r["id"])
        for r in b.q("SELECT e.id, e.data, fu.nome FROM exames e JOIN funcionarios fu ON fu.id=e.funcionario_id WHERE e.enviado_em IS NULL"):
            vence(prazo_esocial_dia15(ler_data(r["data"])).isoformat(), f"S-2220 de {r['nome']}", "exames", r["id"])
    for r in b.q("SELECT * FROM incidentes WHERE cat_em IS NULL"):
        if r["tipo"] in COM_CAT:
            p = prazo_cat(ler_data(r["data"]), r["tipo"] == "Acidente fatal")
            a.append((1, f"CAT pendente ({r['local']}), prazo {p:%d/%m/%Y}", "incidentes", r["id"]))
    for r in b.q("SELECT * FROM epis"):
        if r["estoque"] <= r["minimo"]:
            a.append((2, f"Estoque baixo: {r['nome']} ({r['estoque']})", "epis", r["id"]))
        if r["estoque"]:
            vence(r["validade"], f"Validade de {r['nome']}", "epis", r["id"])
    for r in b.q("SELECT * FROM acoes WHERE situacao<>'Concluída'"):
        vence(r["prazo"], f"Ação: {r['o_que']}", "acoes", r["id"])
    com_acao = {r["risco_id"] for r in b.q("SELECT DISTINCT risco_id FROM acoes WHERE risco_id IS NOT NULL")}
    for r in b.q("SELECT * FROM riscos"):
        vence(somar_meses(ler_data(r["avaliado_em"]), 24).isoformat(), f"Avaliação do risco: {r['perigo']}", "riscos", r["id"])
        nivel = nivel_risco(int(r["probabilidade"]), int(r["severidade"]))
        if nivel in ("Alto", "Crítico") and r["id"] not in com_acao:
            a.append((1, f"Risco {nivel.lower()} sem plano de ação: {r['perigo']}", "riscos", r["id"]))
    for r in b.q("SELECT * FROM ativos"):
        vence(r["proxima"], f"Inspeção de {r['tag']}", "ativos", r["id"])
        if r["condicao"] != "Conforme":
            a.append((1, f"{r['tag']}: {r['condicao'].lower()}", "ativos", r["id"]))
    for r in b.q("SELECT * FROM unidades"):
        if (r["carga_kw"] or 0) > 75 and r["prontuario"] == "Não":
            a.append((1, f"{r['nome']}: acima de 75 kW sem prontuário elétrico", "unidades", r["id"]))
        if r["unifilar"] == "Não":
            a.append((1, f"{r['nome']}: diagrama unifilar desatualizado", "unidades", r["id"]))
    for r in b.q("SELECT * FROM permissoes WHERE situacao='Liberada' AND fim<:a", a=agora().isoformat(timespec="minutes")):
        a.append((1, f"PT nº {r['id']} passou do horário e não foi encerrada", "permissoes", r["id"]))
    return sorted(a)
