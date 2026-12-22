"""Relatórios em PDF: ficha de EPI, permissão de trabalho, inventário de riscos (PGR) e pendências."""
import io
from xml.sax.saxutils import escape
from flask import Response, abort, current_app, g, render_template, request
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
import regras
from acesso import br, exige, refs, rotulos_ref
from banco import alertas, auditar, db
from modulos import MODULOS
from regras import agora

EST = getSampleStyleSheet()
NORMAL = ParagraphStyle("n", parent=EST["Normal"], fontSize=9, leading=11.5)
PEQ = ParagraphStyle("p", parent=NORMAL, fontSize=8, leading=10)
TIT = ParagraphStyle("t", parent=EST["Title"], fontSize=15, leading=19, spaceAfter=4, alignment=0)
SUB = ParagraphStyle("s", parent=EST["Heading2"], fontSize=11, leading=14, spaceBefore=10, spaceAfter=4)
PETROLEO = colors.HexColor("#12404f")


def p(texto, estilo=NORMAL):
    return Paragraph(escape("" if texto is None else str(texto)), estilo)


def tabela(cab, linhas, larguras):
    t = Table([[p(c, PEQ) for c in cab]] + [[p(v, PEQ) for v in l] for l in linhas],
              colWidths=larguras, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfe8e6")),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#8a9a97")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def campos(pares):
    t = Table([[p(k, PEQ), p(v)] for k, v in pares], colWidths=[4.2 * cm, None])
    t.setStyle(TableStyle([("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#cfd9d8"))]))
    return t


def assinaturas(nomes):
    celulas = [[p("_" * 26, NORMAL) for _ in nomes], [p(n, PEQ) for n in nomes]]
    t = Table(celulas)
    t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("TOPPADDING", (0, 0), (-1, 0), 22)]))
    return KeepTogether([Spacer(1, 10), t])


def pdf(nome, titulo, partes, paisagem=False):
    buf, tam = io.BytesIO(), landscape(A4) if paisagem else A4
    empresa, quando, quem = current_app.config["EMPRESA"], agora(), g.usuario["login"]

    def moldura(c, doc):
        c.saveState()
        c.setFillColor(PETROLEO)
        c.rect(0, tam[1] - 1.3 * cm, tam[0], 1.3 * cm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(1.5 * cm, tam[1] - 0.85 * cm, "SISOT")
        c.setFont("Helvetica", 9)
        c.drawRightString(tam[0] - 1.5 * cm, tam[1] - 0.85 * cm, empresa[:80])
        c.setFillColor(colors.HexColor("#4a5b5f"))
        c.setFont("Helvetica", 7.5)
        c.drawString(1.5 * cm, 0.8 * cm, f"Gerado em {quando:%d/%m/%Y %H:%M} por {quem} | SISOT EDSONSILVA")
        c.drawRightString(tam[0] - 1.5 * cm, 0.8 * cm, f"Página {doc.page}")
        c.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=tam, title=titulo, author=empresa, topMargin=1.9 * cm,
                            bottomMargin=1.5 * cm, leftMargin=1.5 * cm, rightMargin=1.5 * cm)
    doc.build([p(titulo, TIT)] + partes, onFirstPage=moldura, onLaterPages=moldura)
    auditar("GEROU_PDF", titulo)
    return Response(buf.getvalue(), mimetype="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{nome}.pdf"'})


def registrar(app):
    @app.route("/relatorios")
    @exige()
    def relatorios_tela():
        f = rotulos_ref("funcionarios") if g.usuario["perfil"] != "consulta" else {}
        return render_template("relatorios.html", funcionarios=f,
                               pts=db().q("SELECT id, tipo, local, situacao FROM permissoes ORDER BY id DESC LIMIT 50"))

    @app.route("/relatorios/ficha-epi")
    @exige("admin", "tecnico")
    def ficha_epi():
        fid = request.args.get("funcionario", type=int)
        f = db().um("SELECT * FROM funcionarios WHERE id=:i", i=fid)
        if not f:
            abort(404)
        unid = db().val("SELECT nome FROM unidades WHERE id=:i", i=f["unidade_id"]) if f["unidade_id"] else ""
        ent = db().q("""SELECT e.*, p.nome AS epi, p.ca FROM entregas e JOIN epis p ON p.id=e.epi_id
                        WHERE e.funcionario_id=:i ORDER BY e.data, e.id""", i=fid)
        partes = [campos([("Funcionário", f["nome"]), ("Matrícula", f["matricula"]), ("Função", f["funcao"]),
                          ("Setor", f["setor"]), ("Unidade", unid)]),
                  Spacer(1, 8),
                  p("Declaro que recebi gratuitamente os Equipamentos de Proteção Individual listados abaixo, que fui "
                    "orientado sobre o uso correto, a guarda e a conservação, e que devo usá-los apenas para a finalidade "
                    "a que se destinam e comunicar qualquer dano ou extravio (NR-6, itens 6.5.1 e 6.6.1)."),
                  Spacer(1, 8),
                  tabela(["Data", "EPI", "CA", "Qtd.", "Motivo", "Orientado", "Rubrica do trabalhador"],
                         [[br(e["data"]), e["epi"], e["ca"], e["quantidade"], e["motivo"], e["orientado"], ""] for e in ent],
                         [2 * cm, 4.6 * cm, 2.2 * cm, 1.1 * cm, 2.6 * cm, 1.8 * cm, 3.7 * cm]),
                  assinaturas([f["nome"], "Responsável pela entrega"])]
        return pdf(f"ficha-epi-{fid}", "Ficha de controle de entrega de EPI", partes)

    @app.route("/relatorios/pt/<int:i>")
    @exige()
    def pt_pdf(i):
        pt = db().um("SELECT * FROM permissoes WHERE id=:i", i=i)
        if not pt:
            abort(404)
        nomes = refs(MODULOS["permissoes"])["executante_id"]
        feitos = set((pt["checklist"] or "").split("|"))
        partes = [campos([("Situação", pt["situacao"]), ("Tipo", pt["tipo"]), ("Local", pt["local"]),
                          ("Serviço", pt["servico"]), ("Executante", nomes.get(pt["executante_id"], "")),
                          ("Segunda pessoa ou vigia", nomes.get(pt["acompanhante_id"], "não informado")),
                          ("Validade", f"{br(pt['inicio'])} até {br(pt['fim'])}"),
                          ("Oxigênio medido", f"{pt['oxigenio']}%" if pt["oxigenio"] is not None else "não se aplica"),
                          ("Observação", pt["observacao"] or ""), ("Liberada por", pt["liberada_por"] or "não liberada"),
                          ("Encerrada ou cancelada em", br(pt["encerrada_em"]) or "")]),
                  p("Checklist", SUB),
                  tabela(["Item", "Conferido"], [[x, "SIM" if x in feitos else "NÃO"] for x in regras.CHECKLIST[pt["tipo"]]],
                         [14.5 * cm, 3.5 * cm]),
                  assinaturas(["Emitente", "Executante", "Segunda pessoa ou vigia"]),
                  assinaturas(["Encerramento: responsável", "Data e hora"]),
                  Spacer(1, 6), p("Projeto de estudo: não substitui a PT oficial nem a decisão do responsável técnico.", PEQ)]
        return pdf(f"pt-{i}", f"Permissão de Trabalho nº {i}", partes)

    @app.route("/relatorios/pgr")
    @exige()
    def pgr_pdf():
        riscos = db().q("SELECT * FROM riscos ORDER BY setor, atividade")
        acoes = db().q("SELECT * FROM acoes ORDER BY prazo")
        partes = [p("Inventário de riscos (NR-1, item 1.5.7.3)", SUB),
                  tabela(["Setor", "Atividade", "Tipo", "Perigo ou fator de risco", "Possível lesão ou agravo", "P", "S",
                          "Nível", "Medida de prevenção", "Nível da medida", "Avaliado em"],
                         [[r["setor"], r["atividade"], r["tipo"], r["perigo"], r["dano"], r["probabilidade"], r["severidade"],
                           regras.nivel_risco(int(r["probabilidade"]), int(r["severidade"])), r["medida"], r["hierarquia"],
                           br(r["avaliado_em"])] for r in riscos],
                         [2.3 * cm, 2.6 * cm, 2.1 * cm, 3.1 * cm, 2.9 * cm, 0.7 * cm, 0.7 * cm, 1.8 * cm, 4.2 * cm, 2.4 * cm, 1.9 * cm]),
                  p("Plano de ação (NR-1, item 1.5.5.2)", SUB),
                  tabela(["O que", "Por que", "Responsável", "Prazo", "Custo (R$)", "Situação", "Verificação de eficácia"],
                         [[a["o_que"], a["por_que"], a["quem"], br(a["prazo"]),
                           f"{a['custo']:.2f}".replace(".", ",") if a["custo"] is not None else "", a["situacao"], a["eficacia"] or ""]
                          for a in acoes],
                         [5 * cm, 4.5 * cm, 3 * cm, 2 * cm, 2 * cm, 2.3 * cm, 6 * cm]),
                  p("Matriz 5x5 (probabilidade x severidade): faixas definidas pela organização. "
                    "O inventário e o plano devem ser datados e assinados (NR-1, item 1.5.7.2).", PEQ),
                  assinaturas(["Responsável pela organização", "Data"])]
        return pdf("pgr-inventario", "PGR: inventário de riscos e plano de ação", partes, paisagem=True)

    @app.route("/relatorios/pendencias")
    @exige()
    def pendencias_pdf():
        lista = alertas(g.usuario["perfil"] != "consulta")
        partes = [p(f"{len(lista)} pendência(s) em {agora():%d/%m/%Y}."), Spacer(1, 6),
                  tabela(["Prioridade", "Pendência", "Módulo"],
                         [["URGENTE" if gr == 1 else "Atenção", t, MODULOS[m]["titulo"]] for gr, t, m, _ in lista],
                         [2.5 * cm, 11.5 * cm, 4 * cm])]
        return pdf("pendencias", "Pendências de SST", partes)
