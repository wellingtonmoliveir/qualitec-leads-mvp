"""Captação de leads da Qualitec Automação.

Recebe o POST do formulário da landing page (via API Gateway HTTP API,
payload format 2.0), valida, grava o lead no DynamoDB e avisa a
Qualitec por e-mail através do SNS.
"""

import json
import os
import re
import uuid
from datetime import datetime, timezone

import boto3

TABLE_NAME = os.environ["TABLE_NAME"]
TOPIC_ARN = os.environ["TOPIC_ARN"]
ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "https://www.qualitecautomacao.com.br")

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)
sns = boto3.client("sns")

CAMPOS_OBRIGATORIOS = ["nome", "empresa", "whatsapp", "email", "necessidade"]


def resposta(status, corpo):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": ALLOWED_ORIGIN,
            "Access-Control-Allow-Methods": "POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
        },
        "body": json.dumps(corpo, ensure_ascii=False),
    }


def normalizar_telefone(valor):
    """Mantém só dígitos; exige DDD + número (10 ou 11 dígitos)."""
    digitos = re.sub(r"\D", "", valor or "")
    if digitos.startswith("55") and len(digitos) in (12, 13):
        digitos = digitos[2:]
    return digitos


def email_valido(valor):
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", valor or ""))


def lambda_handler(event, context):
    try:
        corpo_bruto = event.get("body") or "{}"
        dados = json.loads(corpo_bruto)
    except (json.JSONDecodeError, TypeError):
        return resposta(400, {"erro": "Dados inválidos. Confira o formulário e tente de novo."})

    # Honeypot: campo invisível que humano não preenche. Se veio
    # preenchido, é robô. Respondemos como sucesso para não ensinar o robô.
    if dados.get("site"):
        return resposta(201, {"mensagem": "Recebido! Entraremos em contato em breve."})

    faltando = [c for c in CAMPOS_OBRIGATORIOS if not str(dados.get(c, "")).strip()]
    if faltando:
        return resposta(400, {"erro": "Preencha todos os campos obrigatórios."})

    if dados.get("consentimento") is not True:
        return resposta(400, {"erro": "É preciso autorizar o contato para enviar."})

    telefone = normalizar_telefone(dados["whatsapp"])
    if len(telefone) not in (10, 11):
        return resposta(400, {"erro": "Confira o WhatsApp com DDD, por favor."})

    if not email_valido(dados["email"]):
        return resposta(400, {"erro": "Confira o e-mail, por favor."})

    lead = {
        "lead_id": str(uuid.uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "novo",
        "nome": str(dados["nome"]).strip()[:120],
        "empresa": str(dados["empresa"]).strip()[:160],
        "whatsapp": telefone,
        "email": str(dados["email"]).strip().lower()[:160],
        "necessidade": str(dados["necessidade"]).strip()[:80],
        "mensagem": str(dados.get("mensagem", "")).strip()[:1000],
        "segmento": str(dados.get("segmento", "clinicas")).strip()[:40],
        "origem": str(dados.get("origem", "landing-clinicas")).strip()[:80],
        "consentimento": True,
    }

    try:
        table.put_item(Item=lead)
        sns.publish(
            TopicArn=TOPIC_ARN,
            Subject=f"[Qualitec] Novo lead: {lead['empresa']} ({lead['necessidade']})"[:100],
            Message=(
                "Novo lead pelo site da Qualitec Automação\n\n"
                f"Nome: {lead['nome']}\n"
                f"Empresa/condomínio: {lead['empresa']}\n"
                f"WhatsApp: {lead['whatsapp']}\n"
                f"E-mail: {lead['email']}\n"
                f"Necessidade: {lead['necessidade']}\n"
                f"Mensagem: {lead['mensagem'] or '-'}\n"
                f"Segmento: {lead['segmento']} | Origem: {lead['origem']}\n"
                f"Recebido em: {lead['created_at']}\n"
                f"ID do lead: {lead['lead_id']}"
            ),
        )
    except Exception:
        # Não vaza detalhe interno para o visitante.
        print("Erro ao gravar lead ou publicar aviso")
        return resposta(500, {"erro": "Não conseguimos registrar agora. Tente de novo ou chame no WhatsApp (81) 9.9735-2055."})

    return resposta(201, {"mensagem": "Recebido! A Qualitec entra em contato em breve para agendar seu diagnóstico gratuito."})
