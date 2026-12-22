"""Regras técnicas do SISOT: só cálculo, sem banco e sem tela (fácil de testar)."""
import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

# O servidor pode estar em outro fuso (o Render usa UTC). Todas as datas usam este.
FUSO = ZoneInfo(os.environ.get("FUSO", "America/Recife"))


def agora():
    return datetime.now(FUSO).replace(tzinfo=None, microsecond=0)


def hoje():
    return agora().date()

# Meses até a reciclagem. None = a norma não fixa prazo; a empresa define.
TREINAMENTOS = {
    "NR-01 Integração": None,
    "NR-06 Uso de EPI": None,
    "NR-10 Básico": 24,          # NR-10, 10.8.8.2
    "NR-10 SEP": 24,             # NR-10, 10.8.8.2
    "NR-33 Trabalhador e vigia": 12,   # NR-33, Anexo III
    "NR-33 Supervisor de entrada": 12,  # NR-33, Anexo III
    "NR-35 Trabalho em altura": 24,    # NR-35
    "NR-38 Limpeza urbana": None,      # NR-38, 38.9.9
}

# Treinamentos aceitos para cada tipo de permissão de trabalho (PT)
TREINO_DA_PT = {
    "Trabalho em altura": ["NR-35 Trabalho em altura"],
    "Espaço confinado": ["NR-33 Trabalhador e vigia", "NR-33 Supervisor de entrada"],
    "Eletricidade": ["NR-10 Básico"],
    "Poda de árvores": ["NR-38 Limpeza urbana"],
    "Trabalho a quente": [],
}
EXIGE_DUPLA = {"Espaço confinado", "Eletricidade"}
PT_MAX_HORAS = 12  # decisão do projeto: uma PT cobre no máximo um turno

COMUNS = ["Análise de risco feita com a equipe", "Área isolada e sinalizada",
          "EPI inspecionado e em uso", "Plano de emergência e comunicação testados"]
CHECKLIST = {
    "Trabalho em altura": COMUNS + ["Ponto de ancoragem verificado", "Condição do tempo favorável",
                                    "Resgate planejado (suspensão inerte)"],
    "Espaço confinado": COMUNS + ["Energias bloqueadas e etiquetadas", "Ventilação em operação",
                                  "Inflamáveis e tóxicos dentro dos limites definidos pelo responsável técnico",
                                  "Monitoramento contínuo da atmosfera", "Vigia do lado de fora",
                                  "Equipe de resgate disponível"],
    # Sequência de desenergização da NR-10, 10.5.1. A ordem importa!
    "Eletricidade": COMUNS + ["1. Seccionamento", "2. Impedimento de reenergização (bloqueio e etiqueta)",
                              "3. Constatação da ausência de tensão",
                              "4. Aterramento temporário com equipotencialização",
                              "5. Proteção dos elementos energizados na zona controlada",
                              "6. Sinalização de impedimento de reenergização"],
    "Poda de árvores": COMUNS + ["Distância da rede elétrica avaliada (NR-10)",
                                 "Trânsito e pedestres controlados", "Ferramentas apropriadas, sem corte por impacto"],
    "Trabalho a quente": COMUNS + ["Inflamáveis removidos ou protegidos", "Extintor ao lado",
                                   "Observador de fogo definido"],
}
COM_CAT = {"Acidente sem afastamento", "Acidente com afastamento", "Acidente fatal", "Acidente de trajeto"}


def ler_data(texto):
    return date.fromisoformat(texto[:10])


def somar_meses(d, meses):
    total = d.month - 1 + meses
    ano, mes = d.year + total // 12, total % 12 + 1
    ultimo = (date(ano + mes // 12, mes % 12 + 1, 1) - timedelta(days=1)).day
    return date(ano, mes, min(d.day, ultimo))


def nivel_risco(probabilidade, severidade):
    """Matriz 5x5. As faixas são critério do projeto; a empresa deve definir as dela (NR-1)."""
    nota = probabilidade * severidade
    if nota >= 16:
        return "Crítico"
    if nota >= 10:
        return "Alto"
    return "Moderado" if nota >= 5 else "Baixo"


def prazo_cat(data_acidente, fatal=False):
    """Primeiro dia útil seguinte; morte = no mesmo dia. NÃO considera feriados."""
    if fatal:
        return data_acidente
    d = data_acidente + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def prazo_esocial_dia15(d):
    """S-2220: dia 15 do mês seguinte ao exame."""
    return somar_meses(d.replace(day=1), 1).replace(day=15)


def taxas(acidentes_afastamento, dias, horas):
    """Frequência e gravidade por 1 milhão de horas trabalhadas."""
    if not horas:
        return None, None
    return round(acidentes_afastamento * 1e6 / horas, 2), round(dias * 1e6 / horas, 2)


def bloqueios_pt(pt, treinos_ok, aso_ok, momento=None):
    """Motivos que IMPEDEM liberar a PT. Lista vazia = pode liberar."""
    momento = momento or agora()
    tipo, motivos = pt["tipo"], []
    feitos = set((pt["checklist"] or "").split("|"))
    faltam = [i for i in CHECKLIST[tipo] if i not in feitos]
    if faltam:
        motivos.append("Checklist incompleto: " + "; ".join(faltam))
    inicio, fim = datetime.fromisoformat(pt["inicio"]), datetime.fromisoformat(pt["fim"])
    if fim <= inicio:
        motivos.append("O fim precisa ser depois do início")
    elif fim - inicio > timedelta(hours=PT_MAX_HORAS):
        motivos.append(f"A PT passa de {PT_MAX_HORAS} horas (um turno)")
    if fim <= momento:
        motivos.append("O horário da PT já terminou")
    pessoas = [p for p in (pt["executante_id"], pt["acompanhante_id"]) if p]
    if tipo in EXIGE_DUPLA and len(set(pessoas)) < 2:
        motivos.append("Esta atividade exige duas pessoas diferentes")
    for p in dict.fromkeys(pessoas):
        if TREINO_DA_PT[tipo] and not treinos_ok(p, TREINO_DA_PT[tipo], pt["fim"][:10]):
            motivos.append(f"Funcionário nº {p} sem treinamento válido: " + " ou ".join(TREINO_DA_PT[tipo]))
        if not aso_ok(p, pt["fim"][:10]):
            motivos.append(f"Funcionário nº {p} sem ASO apto e dentro do prazo")
    if tipo == "Espaço confinado":
        o2 = pt["oxigenio"]
        if o2 is None or not 19.5 <= o2 <= 23:
            motivos.append("Oxigênio não medido ou fora de 19,5% a 23%")
        elif o2 != 20.9 and not pt["observacao"]:
            motivos.append("Oxigênio diferente de 20,9%: registre a causa conhecida e controlada na observação")
    return motivos
