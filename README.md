# SISOT

**Sistema Integrado de Segurança Ocupacional e Tecnologia | EDSONSILVA**

Sistema web de gestão de Segurança e Saúde no Trabalho (SST) para empresas industriais, de saneamento e de manutenção. Feito em Python e Flask, roda no computador (SQLite) ou na internet (PostgreSQL), com segurança de acesso e proteção de dados.

![Painel do SISOT](painel-sisot.png)

## O que o sistema faz

| Área | Recursos |
|---|---|
| Gestão de riscos (NR-1) | Inventário com matriz 5x5, plano de ação 5W2H, revisão a cada 2 anos, PGR em PDF |
| EPI (NR-6) | Estoque, validade do CA, entrega com baixa automática, ficha de EPI em PDF |
| Treinamentos e exames | Vencimento calculado pela norma, ASO apto/inapto, prazo do S-2220 |
| Incidentes | Quase acidente a acidente fatal, 5 porquês, prazo da CAT, taxas de frequência e gravidade |
| Permissão de trabalho | Altura, espaço confinado, eletricidade, poda e trabalho a quente; só libera com checklist, treinamento e ASO válidos |
| Elétrica (NR-10) | Desenergização em 6 passos, prontuário acima de 75 kW, diagrama unifilar, inspeções |
| Normas | 43 exigências com solução prática, fonte e avaliação de conformidade |
| Anexos | PDF, JPG e PNG até 5 MB, com tipo conferido pelo conteúdo do arquivo |
| Alertas | Painel de pendências e e-mail diário automático |

## Segurança e LGPD

- Senhas em hash, verificação em duas etapas (aplicativo autenticador) e códigos de recuperação
- Convite e recuperação de senha por link de uso único, com validade
- Bloqueio após 5 senhas erradas, limite por endereço IP e sessão que expira em 30 minutos
- Perfis admin, técnico e consulta; consulta não vê dados de saúde
- Proteção CSRF, cabeçalhos de segurança (CSP, HSTS) e HTTPS na internet
- Trilha de auditoria encadeada por hash e eventos em JSON nos logs do servidor
- Página de privacidade, exportação dos dados do titular (art. 18) e cópia de segurança

## Rodar no computador (Windows)

```
python -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python dados_demo.py
venv\Scripts\python app.py
```

Abra `http://127.0.0.1:5000`. Testes: `venv\Scripts\python -m pytest`

## Publicar na internet

Veja o passo a passo em [PUBLICAR.md](PUBLICAR.md). Usa somente planos gratuitos: Render (site), Neon (banco), Brevo (e-mail) e GitHub Actions (alertas diários).

## Mapa dos arquivos

| Arquivo | Função |
|---|---|
| `app.py` | Inicia o sistema, telas dos módulos, PT, normas e auditoria |
| `contas.py` | Login, duas etapas, senhas e usuários |
| `extras.py` | Anexos, alertas por e-mail, backup e dados do titular |
| `relatorios.py` | PDFs |
| `banco.py` | Tabelas, consultas, auditoria e alertas |
| `regras.py` | Regras técnicas e prazos das normas |
| `modulos.py` | Campos de cada cadastro |
| `normas.py` | Exigências, soluções e fontes |
| `config.py` | Configuração por variáveis de ambiente |
| `testes/` | 26 testes automatizados (SQLite e PostgreSQL) |

## Decisões do projeto e limites

- Faixas da matriz 5x5, PT de até 12 horas e duas pessoas em toda PT elétrica são decisões do projeto, não exigências literais das normas.
- O prazo da CAT considera fins de semana, mas não feriados. O sistema não envia eventos ao eSocial; ele controla os prazos.
- A nova NR-10 (Portaria MTE 737/2026) vale a partir de 01/06/2027 e ainda não foi incorporada.
- Itens marcados como "Verificar" na tela de normas exigem leitura do texto oficial.
- Não substitui PGR, PCMSO, PT assinada nem o responsável técnico.

## Sobre o desenvolvimento

Projeto idealizado por Edson Silva, técnico em Segurança do Trabalho e estudante de Análise e Desenvolvimento de Sistemas. O código foi desenvolvido com apoio de inteligência artificial e está em estudo e evolução pelo autor.
