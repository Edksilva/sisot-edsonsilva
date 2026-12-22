"""Preenche o SISOT com dados FICTÍCIOS para teste. Nunca rode na empresa real.
Uso: python dados_demo.py"""
from datetime import date, timedelta
from app import criar_app
from banco import db
from regras import agora, hoje


def preencher():
    b, H = db(), hoje()
    d = lambda dias: (H + timedelta(days=dias)).isoformat()
    por = b.inserir
    if b.val("SELECT COUNT(*) FROM funcionarios"):
        return False
    u = por("unidades", nome="Base Operacional Modelo", cidade="Cidade Fictícia", carga_kw=112, prontuario="Não", unifilar="Sim")
    f = [por("funcionarios", nome=n, matricula=m, funcao=c, setor=s, unidade_id=u, situacao="Ativo") for n, m, c, s in [
        ("Trabalhador Exemplo A", "F001", "Eletrotécnico", "Manutenção"), ("Trabalhador Exemplo B", "F002", "Eletricista", "Manutenção"),
        ("Trabalhador Exemplo C", "F003", "Coletor", "Coleta"), ("Trabalhador Exemplo D", "F004", "Varredor", "Varrição")]]
    for i, c, dt, v, h in [(f[0], "NR-10 Básico", -200, 530, 40), (f[1], "NR-10 Básico", -710, 20, 40),
                           (f[0], "NR-35 Trabalho em altura", -750, -20, 8), (f[2], "NR-38 Limpeza urbana", -100, None, 8)]:
        por("treinamentos", funcionario_id=i, curso=c, data=d(dt), horas=h, instrutor="Instrutor fictício", vencimento=d(v) if v else None)
    for n, i in enumerate(f):
        por("exames", funcionario_id=i, tipo="Periódico", data=d(-120), resultado="Apto", proximo=d([245, 245, 15, -5][n]), enviado_em=d(-110))
    e = por("epis", nome="Luva isolante", ca="FICTÍCIO-1", ca_validade=d(400), comprado_em=d(-60), validade=d(300), estoque=8, minimo=4)
    por("epis", nome="Luva de segurança para coleta", ca="FICTÍCIO-2", ca_validade=d(-10), comprado_em=d(-90), validade=d(500), estoque=3, minimo=20)
    por("entregas", funcionario_id=f[0], epi_id=e, quantidade=1, data=d(-30), motivo="Primeira entrega", orientado="Sim")
    r = [por("riscos", setor=s, atividade=a, tipo=t, perigo=p, dano=dn, probabilidade=pr, severidade=sv, medida=m, hierarquia=hi, avaliado_em=d(av))
         for s, a, t, p, dn, pr, sv, m, hi, av in [
        ("Manutenção", "Troca de disjuntor", "Elétrico", "Choque e arco elétrico", "Queimadura, parada cardíaca", "3", "5", "Desenergizar em 6 passos", "1. Eliminação", -100),
        ("Coleta", "Coleta na rua", "Acidente", "Atropelamento", "Fraturas, morte", "4", "5", "Sinalização e rota planejada", "3. Administrativa", -60),
        ("Coleta", "Manuseio de sacos", "Biológico", "Perfurocortantes", "Corte, infecção", "4", "3", "Luva e orientação à população", "4. EPI", -60),
        ("Varrição", "Varrição ao sol", "Físico", "Calor e radiação solar", "Exaustão, queimadura", "4", "2", "Horário, água e sombra", "3. Administrativa", -715),
        ("Operação", "Rota com equipe reduzida", "Psicossocial", "Sobrecarga de trabalho", "Estresse ocupacional", "3", "3", "Rever dimensionamento com a equipe", "3. Administrativa", -20)]]
    por("acoes", o_que="Comprar kit de bloqueio e etiquetagem", por_que="Impedir religação durante manutenção", risco_id=r[0], quem="Manutenção", prazo=d(12), situacao="Em andamento", custo=1800)
    por("acoes", o_que="Revisar sinalização das rotas", por_que="Reduzir atropelamento", risco_id=r[1], quem="Operação", prazo=d(-4), situacao="Aberta")
    por("incidentes", data=d(-40), tipo="Quase acidente", local="Rota 2", descricao="Veículo passou perto do coletor", dias=0)
    por("incidentes", data=d(-25), tipo="Acidente com afastamento", funcionario_id=f[2], local="Rota 5", descricao="Corte com vidro em saco sem proteção",
        causa="Vidro descartado sem identificação; falta de campanha com moradores", dias=4, cat_em=d(-24))
    por("ativos", tag="QGBT-01", tipo="Quadro elétrico", unidade_id=u, tensao="Baixa tensão", inspecionado_em=d(-170), proxima=d(10),
        condicao="Com pendência", achados="Aquecimento em borne do disjuntor geral")
    for m in range(1, H.month + 1):
        por("horas", mes=date(H.year, m, 1).isoformat(), horas=8800)
    ini = agora().replace(minute=0, second=0) + timedelta(hours=1)
    por("permissoes", tipo="Eletricidade", local="QGBT-01", servico="Trocar disjuntor com aquecimento", executante_id=f[0], acompanhante_id=f[1],
        inicio=ini.isoformat(timespec="minutes"), fim=(ini + timedelta(hours=3)).isoformat(timespec="minutes"))
    b.commit()
    return True


if __name__ == "__main__":
    app = criar_app()
    if app.config["PRODUCAO"]:
        raise SystemExit("Bloqueado: não coloque dados fictícios no sistema da empresa.")
    with app.app_context():
        print("Dados fictícios criados." if preencher() else "Já existem dados. Nada foi alterado.")
