# Como publicar o SISOT na internet (gratuito)

Tempo: cerca de 1 hora. Você vai criar 3 contas gratuitas: **Neon** (banco), **Brevo** (e-mail) e **Render** (site). Use o seu e-mail e anote tudo em local seguro.

> **Antes de colocar dados reais:** a empresa precisa aprovar o uso, indicar o encarregado de dados (LGPD) e revisar a página de privacidade. Teste primeiro com dados fictícios.

## 1. Banco de dados no Neon

1. Entre em https://neon.com e crie uma conta.
2. Crie um projeto chamado `sisot`. Escolha a região **AWS US East (N. Virginia)**, a mesma do Render.
3. Clique em **Connect** e copie a **connection string**. Ela começa com `postgresql://` e termina com `sslmode=require`.
4. Guarde: este é o valor de `DATABASE_URL`. **Ele dá acesso total ao banco: nunca coloque no GitHub.**

## 2. E-mail no Brevo

1. Entre em https://www.brevo.com e crie uma conta gratuita.
2. Em **Senders, Domains & Dedicated IPs**, cadastre e confirme o e-mail remetente.
3. Em **SMTP & API**, aba **SMTP**, gere uma **chave SMTP**.
4. Guarde: o **login SMTP** (`SMTP_USUARIO`), a **chave SMTP** (`SMTP_SENHA`) e o e-mail confirmado (`EMAIL_REMETENTE`).

## 3. Código no GitHub

1. Publique esta pasta pelo GitHub Desktop (**File > Add local repository**, depois **Publish repository**).
2. Confira na aba **Changes** que não aparecem `instance`, `venv`, `.env` nem arquivos `.db`.

## 4. Site no Render

1. Entre em https://render.com com a sua conta do GitHub.
2. Clique em **New > Blueprint** e escolha o repositório do SISOT. O Render lê o arquivo `render.yaml`.
3. Preencha os valores pedidos:

| Variável | O que colocar |
|---|---|
| `DATABASE_URL` | A connection string do Neon |
| `URL_BASE` | Deixe `https://sisot.onrender.com` por enquanto (ajuste no passo 5) |
| `CHAVE_PRIMEIRO_ACESSO` | Uma frase longa só sua. Serve para criar o primeiro administrador |
| `EMPRESA_NOME` | Nome da empresa |
| `ENCARREGADO_NOME` e `ENCARREGADO_EMAIL` | Encarregado de dados (LGPD) |
| `SMTP_USUARIO`, `SMTP_SENHA`, `EMAIL_REMETENTE` | Dados do Brevo |

4. Clique em **Deploy** e espere ficar **Live** (alguns minutos).

## 5. Primeiro acesso

1. Copie o endereço do site no topo da página do Render (ex.: `https://sisot-abcd.onrender.com`).
2. Em **Environment**, troque `URL_BASE` por esse endereço, sem barra no fim, e salve.
3. Abra o endereço. Preencha a chave de primeiro acesso e crie o administrador.
4. O sistema pede a verificação em duas etapas. Leia o código QR no Google Authenticator ou Microsoft Authenticator.
5. **Guarde os 8 códigos de recuperação fora do celular.** Sem eles e sem o celular, você perde o acesso de administrador.

## 6. Alertas diários por e-mail

1. No Render, em **Environment**, copie o valor de `TAREFA_TOKEN`.
2. No GitHub, abra o repositório e vá em **Settings > Secrets and variables > Actions > New repository secret**. Crie:
   - `SISOT_URL`: o endereço do site
   - `SISOT_TAREFA_TOKEN`: o valor copiado
3. Em **Actions > Alertas diários do SISOT**, clique em **Run workflow** para testar.

Os alertas saem de segunda a sexta às 7h. O GitHub desativa agendamentos de repositórios públicos sem atividade por 60 dias: faça um commit ou reative em **Actions** quando receber o aviso.

## Limites dos planos gratuitos (conferidos em 22/12/2026)

| Serviço | Limite | O que significa |
|---|---|---|
| Render | Dorme após 15 minutos sem acesso | O primeiro acesso do dia demora cerca de 1 minuto |
| Neon | 1 GB de armazenamento | Os anexos ficam limitados a 700 MB (`COTA_ANEXOS_MB`) |
| Neon | Restauração de até 6 horas | Baixe a cópia de segurança toda semana em **Usuários** |
| Brevo | 300 e-mails por dia | Suficiente para alertas e convites |

O banco gratuito do próprio Render **apaga os dados em 30 dias**. Por isso o SISOT usa o Neon.

## Antes de usar com dados reais

- [ ] Empresa aprovou o uso e indicou o encarregado
- [ ] Página de privacidade revisada
- [ ] Administrador com duas etapas e códigos guardados
- [ ] Pelo menos dois administradores (se um perder o acesso, o outro redefine)
- [ ] Cópia de segurança semanal combinada
- [ ] Usuários orientados a não registrar diagnósticos no sistema

Para uso com muitos funcionários ou sem tolerância à espera de 1 minuto, o caminho é o plano pago do Render, que não dorme.
