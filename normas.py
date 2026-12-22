"""Base de exigências. situação da fonte:
C = conferido em 16/12/2026 em consulta ao texto da norma ou à fonte indicada
V = VERIFICAR no texto oficial antes de usar em empresa real"""
G = "https://www.guiatrabalhista.com.br/legislacao/nr/"
MTE = ("https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/"
       "comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/")
N1, N10 = MTE + "nr-01-atualizada-2025-i.pdf", G + "nr10.htm"
LGPD = "https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm"
STF = "https://noticias.stf.jus.br/postsnoticias/relator-prorroga-suspensao-de-sancoes-sobre-riscos-psicossociais-no-trabalho/"
CAT = ("https://goias.gov.br/educacao/wp-content/uploads/sites/40/files/SESMT/"
       "CAT-COMUNICACAODEACIDENTEDETRABALHO_INSTRUCAOPARAPREENCHIMENTO_S-2210-eSOCIAL.pdf")
# (área, norma, o que a empresa precisa, como o técnico resolve, módulo, fonte, situação)
EXIGENCIAS = [
 ("Gestão", "NR-1, 1.5.7", "PGR com inventário de riscos e plano de ação", "Percorrer cada setor, ouvir a equipe, registrar perigo, dano e medida", "riscos", N1, "C"),
 ("Gestão", "NR-1, 1.5.5.2", "Plano de ação para as medidas de prevenção", "Usar 5W2H: cada ação com dono, prazo e verificação de eficácia", "acoes", N1, "C"),
 ("Gestão", "NR-1, 1.5.4.4.6", "Rever a avaliação de riscos a cada 2 anos, ou antes nos casos previstos", "O SISOT avisa quando a avaliação vence; rever também após acidente ou mudança", "riscos", N1, "C"),
 ("Gestão", "NR-1, 1.5.7.3.3.1", "Guardar o histórico do inventário por no mínimo 20 anos", "Exportar e arquivar cópias com data; a auditoria registra quem mudou", "riscos", N1, "C"),
 ("Gestão", "NR-1, 1.4.1 g", "Seguir a hierarquia das medidas de prevenção", "Perguntar primeiro: dá para eliminar? Proteger todos? EPI fica por último", "riscos", N1, "C"),
 ("Gestão", "NR-1, 1.5.3.1.4", "Incluir fatores psicossociais. Multas suspensas pelo STF (ADPF 1316) até cerca do fim de dez/2026; a obrigação continua", "Avaliar a organização do trabalho (sobrecarga, assédio), nunca diagnosticar pessoas", "riscos", STF, "C"),
 ("Gestão", "NR-1, 1.5.5.5", "Analisar os acidentes", "Aplicar os 5 porquês e gerar ação para a causa, não para culpar alguém", "incidentes", N1, "C"),
 ("Gestão", "NR-1, 1.5.6", "Estar preparada para emergências", "Definir cenários, responsáveis, contatos e simulados", "acoes", N1, "C"),
 ("Gestão", "NR-1, 1.4.3", "Respeitar o direito de recusa diante de risco grave e iminente", "Parar o serviço, registrar a condição insegura e só voltar após corrigir", "incidentes", N1, "C"),
 ("EPI", "NR-6, 6.5.1 a-c", "Fornecer grátis EPI aprovado e adequado ao risco, com orientação", "Escolher pelo risco do inventário e testar o conforto com quem usa", "epis", G + "nr6.htm", "C"),
 ("EPI", "NR-6, 6.5.1 d e 6.5.1.1", "Registrar a entrega; sistema eletrônico precisa gerar relatório", "Registrar na hora; o botão Exportar CSV gera o relatório", "entregas", G + "nr6.htm", "C"),
 ("EPI", "NR-6, 6.9.2.1", "CA válido na compra; depois vale o prazo do fabricante", "Conferir o CA antes de comprar e a validade do fabricante antes de entregar", "epis", G + "nr6.htm", "C"),
 ("Elétrica", "NR-10, 10.2.3", "Manter diagrama unifilar atualizado", "Comparar o desenho com o quadro real após cada alteração", "unidades", N10, "C"),
 ("Elétrica", "NR-10, 10.2.4", "Prontuário (PIE) acima de 75 kW instalados", "Montar o índice: procedimentos, SPDA, EPC/EPI, treinamentos, testes e relatório técnico", "unidades", N10, "C"),
 ("Elétrica", "NR-10, 10.5.1", "Desenergizar em 6 passos, na ordem", "Seccionar, impedir religação, testar ausência de tensão, aterrar, proteger e sinalizar", "permissoes", N10, "C"),
 ("Elétrica", "NR-10, 10.11.2", "Ordem de serviço com tipo, data, local e procedimento", "Emitir a permissão de trabalho antes de abrir o quadro", "permissoes", N10, "C"),
 ("Elétrica", "NR-10, 10.8.8.2", "Reciclagem a cada 2 anos e em troca de função, retorno ou mudança", "Controlar vencimento e só liberar PT com curso válido", "treinamentos", N10, "C"),
 ("Elétrica", "Portaria MTE 737/2026", "Nova NR-10 vale a partir de 01/06/2027", "Usar o prazo para comparar documentos e treinamentos com o texto novo", "acoes", MTE + "norma-regulamentadora-no-10-nr-10", "C"),
 ("Atividades críticas", "NR-35", "Acima de 2 m: análise de risco, treinamento de 8 h a cada 2 anos e PT se não for rotina", "Planejar ancoragem e resgate antes de subir", "permissoes", G + "nr35.htm", "C"),
 ("Atividades críticas", "NR-35", "Arquivar a documentação por no mínimo 5 anos", "Encerrar a PT no sistema e exportar", "permissoes", G + "nr35.htm", "C"),
 ("Atividades críticas", "NR-33, 33.5.15", "Testar o ar antes de entrar e monitorar sempre", "Medir do lado de fora; qualquer alarme, todos saem", "permissoes", G + "nr33.htm", "C"),
 ("Atividades críticas", "NR-33, 33.3.4", "Vigia do lado de fora, sem outra tarefa", "Nomear o vigia na PT e contar quem entra e sai", "permissoes", G + "nr33.htm", "C"),
 ("Atividades críticas", "NR-33, Anexo III", "Reciclagem anual de 8 h", "O SISOT calcula o vencimento em 12 meses", "treinamentos", G + "nr33.htm", "C"),
 ("Limpeza urbana", "NR-38, 38.9.10", "Treinamento inicial: 4 h de teoria e 4 h de prática", "Treinar no caminhão e na rota real", "treinamentos", G + "nr38.htm", "C"),
 ("Limpeza urbana", "NR-38, 38.4.1", "Vacinação, principalmente tétano e hepatite B", "Acompanhar com o médico do PCMSO; o registro fica no prontuário, não no SISOT", "exames", G + "nr38.htm", "C"),
 ("Limpeza urbana", "NR-38, 38.10.5", "2 vestimentas refletivas no início; troca a cada 6 meses ou se danificar", "Programar a compra semestral", "entregas", G + "nr38.htm", "C"),
 ("Limpeza urbana", "NR-38, 38.3", "Água fresca, higiene e pontos de apoio na rota", "Mapear os pontos por rota e fiscalizar", "acoes", G + "nr38.htm", "C"),
 ("Limpeza urbana", "NR-38, 38.6.1", "Proibido transportar trabalhador do lado externo do veículo", "Conferir a plataforma operacional e as regras do item 38.6.2", "riscos", G + "nr38.htm", "C"),
 ("Limpeza urbana", "NR-38, item 8", "Poda: análise de risco antes; PT, quando necessária, de até 24 h", "Avaliar rede elétrica, trânsito e queda de galhos", "permissoes", G + "nr38.htm", "C"),
 ("Saúde e eSocial", "eSocial S-2210", "CAT até o 1º dia útil seguinte; morte, de imediato", "Atender a vítima primeiro; depois registrar. O SISOT calcula o prazo, mas não conta feriados", "incidentes", CAT, "C"),
 ("Saúde e eSocial", "eSocial S-2220", "Exames até o dia 15 do mês seguinte", "Combinar com a clínica o envio do ASO", "exames", "https://www.gov.br/esocial/pt-br/noticias/nota-orientativa-04-2021-traz-alteracoes-no-prazo-para-envio-dos-eventos-s-2220-e-s-2240", "C"),
 ("Saúde e eSocial", "NR-7", "PCMSO com exames definidos pelo médico", "Levar o inventário de riscos ao médico responsável", "exames", G + "nr7.htm", "V"),
 ("Estrutura", "NR-4", "SESMT conforme grau de risco e número de empregados", "Dimensionar pelo CNAE e pelas tabelas da norma", "", G + "nr4.htm", "V"),
 ("Estrutura", "NR-5", "CIPA, incluindo prevenção ao assédio", "Dimensionar, organizar a eleição e registrar as reuniões", "acoes", G + "nr5.htm", "V"),
 ("Estrutura", "NR-12", "Proteção de máquinas e equipamentos", "Levantar máquinas, proteções, parada de emergência e bloqueio", "riscos", G + "nr12.htm", "V"),
 ("Estrutura", "NR-17", "Ergonomia (AEP e, quando preciso, AET)", "Observar o trabalho real: peso, postura, ritmo e pausas", "riscos", G + "nr17.htm", "V"),
 ("Estrutura", "NR-23", "Prevenção de incêndio conforme a lei estadual", "Seguir as exigências do Corpo de Bombeiros", "acoes", G + "nr23.htm", "V"),
 ("Dados", "LGPD, art. 7, II e art. 11, II, a", "Tratar dados pessoais e de saúde para cumprir obrigação legal", "Guardar só o que as NRs exigem; nada de diagnóstico no sistema", "exames", LGPD, "C"),
 ("Dados", "LGPD, art. 41", "Indicar o encarregado e divulgar o contato", "Preencher o encarregado na página de privacidade do SISOT", "", LGPD, "C"),
 ("Dados", "LGPD, art. 46", "Medidas de segurança contra acesso indevido", "Senha forte, duas etapas, perfis, HTTPS e trilha de auditoria", "", LGPD, "C"),
 ("Dados", "LGPD, art. 48", "Comunicar incidente de segurança à ANPD e ao titular", "Ter um plano: quem avalia, quem comunica e em quanto tempo", "acoes", LGPD, "C"),
 ("Dados", "LGPD, art. 18", "Atender os direitos do titular (acesso, correção)", "Exportar os dados do funcionário pela tela de relatórios", "funcionarios", LGPD, "C"),
]
