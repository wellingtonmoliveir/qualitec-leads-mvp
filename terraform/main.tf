# =============================================================================
# Captação de leads da Qualitec Automação
#
# Landing page (S3 + CloudFront, já existente) -> API Gateway -> Lambda
#   -> DynamoDB (guarda o lead) + SNS (avisa por e-mail)
#
# Tudo aqui é serverless: sem servidor ligado, paga só pelo uso.
# =============================================================================

terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.0"
    }
  }
}

# Região padrão sa-east-1 (São Paulo): os dados dos leads ficam no Brasil,
# o que ajuda na LGPD e deixa a resposta mais rápida para quem acessa daqui.
provider "aws" {
  region = var.aws_region
}

data "aws_caller_identity" "current" {}

# -----------------------------------------------------------------------------
# DynamoDB: a "planilha" de leads, sem servidor de banco para cuidar.
# On-demand = paga por leitura/escrita, sem capacidade reservada.
# PITR = backup contínuo, dá para voltar a tabela a qualquer segundo
# dos últimos 35 dias se algo for apagado por engano.
# -----------------------------------------------------------------------------
resource "aws_dynamodb_table" "leads" {
  name         = "${var.project_name}-leads"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "lead_id"

  attribute {
    name = "lead_id"
    type = "S"
  }

  point_in_time_recovery {
    enabled = true
  }

  tags = { Projeto = var.project_name }
}

# -----------------------------------------------------------------------------
# SNS: o aviso de lead novo. A Lambda publica aqui e o e-mail assinado recebe.
# Depois do apply, a AWS manda um e-mail de confirmação: clique nele,
# senão nenhum aviso chega.
# -----------------------------------------------------------------------------
resource "aws_sns_topic" "avisos" {
  name = "${var.project_name}-avisos"
  tags = { Projeto = var.project_name }
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.avisos.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# -----------------------------------------------------------------------------
# Lambda: o cérebro. Recebe o formulário, valida, grava e avisa.
# O archive_file empacota o handler.py num zip automaticamente, e o
# source_code_hash faz o Terraform atualizar a função quando o código muda.
# -----------------------------------------------------------------------------
data "archive_file" "lambda" {
  type        = "zip"
  source_file = "${path.module}/../lambda/handler.py"
  output_path = "${path.module}/lambda.zip"
}

# Log group criado por nós, com retenção de 30 dias, para o log não
# crescer para sempre (e não custar à toa).
resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.project_name}-leads"
  retention_in_days = 30
  tags              = { Projeto = var.project_name }
}

# Identidade da Lambda: quem ela é quando fala com outros serviços.
resource "aws_iam_role" "lambda" {
  name = "${var.project_name}-lambda"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# Mínimo privilégio: a Lambda só grava nesta tabela, só publica neste
# tópico e só escreve no log dela. Se algo der errado, o estrago é mínimo.
resource "aws_iam_role_policy" "lambda" {
  name = "${var.project_name}-lambda-minimo"
  role = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "GravarLead"
        Effect   = "Allow"
        Action   = ["dynamodb:PutItem"]
        Resource = aws_dynamodb_table.leads.arn
      },
      {
        Sid      = "AvisarLeadNovo"
        Effect   = "Allow"
        Action   = ["sns:Publish"]
        Resource = aws_sns_topic.avisos.arn
      },
      {
        Sid    = "LogsNoCloudWatch"
        Effect = "Allow"
        Action = [
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ]
        Resource = "${aws_cloudwatch_log_group.lambda.arn}:*"
      },
    ]
  })
}

resource "aws_lambda_function" "leads" {
  function_name    = "${var.project_name}-leads"
  role             = aws_iam_role.lambda.arn
  handler          = "handler.lambda_handler"
  runtime          = "python3.12"
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256
  timeout          = 15
  memory_size      = 256

  # O código não guarda endereço fixo: recebe tudo por variável de ambiente.
  environment {
    variables = {
      TABLE_NAME     = aws_dynamodb_table.leads.name
      TOPIC_ARN      = aws_sns_topic.avisos.arn
      ALLOWED_ORIGIN = var.allowed_origin
    }
  }

  depends_on = [aws_cloudwatch_log_group.lambda]
  tags       = { Projeto = var.project_name }
}

# -----------------------------------------------------------------------------
# API Gateway HTTP API: a porta de entrada pública do formulário.
# HTTP API é a versão simples e barata do API Gateway.
# CORS restrito ao domínio do site: só a landing page pode chamar a API
# pelo navegador. Throttling limita abuso (robô tentando inundar).
# -----------------------------------------------------------------------------
resource "aws_apigatewayv2_api" "leads" {
  name          = "${var.project_name}-leads"
  protocol_type = "HTTP"

  cors_configuration {
    allow_origins = [var.allowed_origin]
    allow_methods = ["POST", "OPTIONS"]
    allow_headers = ["content-type"]
    max_age       = 300
  }

  tags = { Projeto = var.project_name }
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = aws_apigatewayv2_api.leads.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.leads.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "post_leads" {
  api_id    = aws_apigatewayv2_api.leads.id
  route_key = "POST /leads"
  target    = "integrations/${aws_apigatewayv2_integration.lambda.id}"
}

# Stage $default com deploy automático: a URL já sai pronta, sem /prod.
resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.leads.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_burst_limit = 20
    throttling_rate_limit  = 10
  }

  tags = { Projeto = var.project_name }
}

# Permissão para o API Gateway acordar a Lambda. Sem isto, a API
# responde erro mesmo com tudo o resto certo.
resource "aws_lambda_permission" "api" {
  statement_id  = "PermitirAPIGatewayInvocar"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.leads.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.leads.execution_arn}/*/*"
}
