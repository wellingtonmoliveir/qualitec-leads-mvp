# Captação de leads da Qualitec Automação (MVP)

Sistema serverless que transforma a landing page em cadastro de clientes
interessados: o visitante preenche o formulário, o lead fica guardado e a
Qualitec recebe aviso na hora. Quatro landings prontas, todas com
diagnóstico gratuito e a mesma API/Lambda:

- **Clínicas** (`landing/clinicas.html`, segmento `clinicas`)
- **Escritórios** (`landing/escritorios.html`, segmento `escritorios`)
- **Condomínios** (`landing/condominios.html`, segmento `condominios`,
  público: síndico e administradora)
- **Consultoria** (`landing/consultoria.html`, segmento `consultoria`,
  público: escritórios de contabilidade, advocacia, arquitetura,
  obras e engenharia; diagnóstico de rotinas de até 1 hora)

Serviços oferecidos nas páginas de clínicas, escritórios e condomínios: controle de acesso facial,
**controle de ponto por facial** (registro de jornada da equipe, diferente
do controle de acesso, que trata de quem entra), CFTV, Wi-Fi e rede,
telefonia IP, **alarme de incêndio**, **suporte a TI**, nuvem e backup,
diagnóstico geral.

## Arquitetura

```
Visitante
   |
   v
Landing pages /clinicas.html, /escritorios.html,
/condominios.html, /consultoria.html        (S3 privado + CloudFront + HTTPS, já existe)
   |  POST JSON
   v
API Gateway HTTP API  POST /leads  (CORS só do domínio do site, throttling)
   |
   v
Lambda Python 3.12                 (valida, anti-spam, normaliza telefone)
   |------------------------------|
   v                              v
DynamoDB (leads)              SNS -> e-mail da Qualitec
on-demand + backup PITR       aviso imediato de lead novo
```

Tudo provisionado com Terraform, IAM de mínimo privilégio: a Lambda só
grava na tabela de leads, só publica no tópico de avisos e só escreve no
log dela.

## Estrutura

- `landing/clinicas.html`, `landing/escritorios.html`,
  `landing/condominios.html`, `landing/consultoria.html` — páginas completas, sem dependências
  externas, mesmo padrão visual e técnico; muda texto, dores e o campo
  `segmento` enviado à API.
- `lambda/handler.py` — a Lambda que recebe, valida e grava o lead.
- `terraform/` — API, Lambda, DynamoDB, SNS, IAM e logs.
- `tests/test_handler.py` — teste local da Lambda com mocks.

## Como publicar (passo a passo)

Pré-requisitos: Terraform instalado, AWS CLI configurada com a sua conta,
e o site já no ar (S3 + CloudFront).

1. **Configure o e-mail de aviso**

   ```bash
   cd terraform
   cp terraform.tfvars.example terraform.tfvars
   # edite terraform.tfvars e coloque o e-mail que recebe os leads
   ```

2. **Crie a infraestrutura**

   ```bash
   terraform init
   terraform plan
   terraform apply
   ```

   No fim, o Terraform mostra o output `api_url`, algo como
   `https://abc123.execute-api.sa-east-1.amazonaws.com/leads`.

3. **Confirme o e-mail do SNS**

   A AWS envia um e-mail "AWS Notification - Subscription Confirmation"
   para o endereço do `terraform.tfvars`. Clique em **Confirm subscription**.
   Sem isso, nenhum aviso de lead chega.

4. **Ligue as landings na API**

   Em cada arquivo de `landing/` (`clinicas.html`, `escritorios.html`,
   `condominios.html`, `consultoria.html`), ache a constante `API_URL`
   no topo do script e cole a mesma URL do passo 2. É uma API só para
   as quatro páginas; o
   campo `segmento` de cada formulário diz de onde o lead veio.

5. **Suba as landings no site**

   Envie os quatro arquivos para o mesmo bucket S3 do site, na raiz, e
   invalide o cache do CloudFront para eles. Ficam acessíveis em
   `https://www.qualitecautomacao.com.br/clinicas.html`,
   `/escritorios.html`, `/condominios.html` e `/consultoria.html`:

   ```bash
   aws s3 cp landing/clinicas.html    s3://SEU-BUCKET/clinicas.html
   aws s3 cp landing/escritorios.html s3://SEU-BUCKET/escritorios.html
   aws s3 cp landing/condominios.html s3://SEU-BUCKET/condominios.html
   aws s3 cp landing/consultoria.html s3://SEU-BUCKET/consultoria.html
   aws cloudfront create-invalidation --distribution-id SUA-DISTRIBUICAO --paths "/clinicas.html" "/escritorios.html" "/condominios.html" "/consultoria.html"
   ```

6. **Teste de verdade**: abra a página, preencha com seus dados e confira
   se o e-mail de aviso chegou e se o lead apareceu na tabela DynamoDB
   (console da AWS > DynamoDB > tabelas > `qualitec-leads` > explorar itens).

## Como testar sem a página (curl)

```bash
curl -X POST "COLE_A_API_URL_AQUI" \
  -H "Content-Type: application/json" \
  -d '{
    "nome": "Teste da Silva",
    "empresa": "Clínica Teste",
    "whatsapp": "(81) 99999-1234",
    "email": "teste@exemplo.com.br",
    "necessidade": "controle-de-acesso",
    "mensagem": "Teste do formulário",
    "consentimento": true,
    "segmento": "clinicas",
    "origem": "curl"
  }'
```

Resposta esperada: `201` com `{"mensagem": "Recebido! ..."}`.

Teste local da Lambda (sem AWS, com mocks):

```bash
python3 -m unittest discover -s tests -v
```

## Custos estimados

No volume inicial (dezenas de leads por mês), praticamente zero:

- **API Gateway HTTP API**: US$ 1,00 por milhão de requisições.
- **Lambda**: nível gratuito de 1 milhão de execuções/mês.
- **DynamoDB on-demand**: frações de centavo por lead gravado; backup PITR
  custa por GB armazenado, irrisório nesse tamanho.
- **SNS**: e-mail dentro do nível gratuito no volume esperado.
- **Logs**: retenção de 30 dias, volume mínimo.

Estimativa realista: **menos de R$ 1 por mês** até a captação crescer muito.

## Segurança e LGPD

- Formulário pede **consentimento explícito** (checkbox obrigatório) antes
  de gravar qualquer dado; o consentimento fica registrado no lead.
- Coletamos só o necessário para contato: nome, empresa, WhatsApp, e-mail,
  necessidade e mensagem. Nada de documento ou dado sensível.
- Dados ficam na região **sa-east-1 (Brasil)**, com backup contínuo (PITR).
- CORS restrito ao domínio do site; throttling na API contra abuso;
  campo honeypot invisível barra robô simples.
- Erros internos não vazam detalhe para o visitante.
- Para atender pedido de exclusão de um lead: apagar o item na tabela
  DynamoDB pelo `lead_id` (console ou CLI) e registrar a solicitação.
- Recomendado: página de privacidade simples no site explicando o uso
  dos dados do formulário.

## Próximos passos

1. **Outras landings** reaproveitando a mesma API, por exemplo
   `/empresas` — muda o texto e o campo `segmento`. Clínicas,
   escritórios, condomínios e consultoria já estão prontas.
2. **Aviso no WhatsApp** além do e-mail, para responder lead em minutos.
3. **Lembrete de 24h**: EventBridge + Lambda que avisa se um lead ficar
   com status `novo` por mais de um dia sem contato.
4. **E-mail automático de boas-vindas** para quem preencheu (SES).
5. **Painel simples de leads** ou exportação semanal em planilha.
6. **Proteção extra anti-spam** (CAPTCHA) se o volume de robôs crescer.
