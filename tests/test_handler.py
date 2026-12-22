"""Teste local da Lambda com mocks de DynamoDB e SNS.

Rode da raiz do projeto:  python3 -m unittest discover -s tests -v
"""

import importlib.util
import json
import os
import sys
import types
import unittest
from unittest.mock import MagicMock

os.environ["TABLE_NAME"] = "qualitec-leads-teste"
os.environ["TOPIC_ARN"] = "arn:aws:sns:sa-east-1:000000000000:qualitec-leads-teste"
os.environ["ALLOWED_ORIGIN"] = "https://www.qualitecautomacao.com.br"

# boto3 falso, para o teste rodar sem conta AWS e sem rede.
mock_table = MagicMock()
mock_sns = MagicMock()
fake_boto3 = types.ModuleType("boto3")
fake_boto3.resource = MagicMock(return_value=MagicMock(Table=MagicMock(return_value=mock_table)))
fake_boto3.client = MagicMock(return_value=mock_sns)
sys.modules["boto3"] = fake_boto3

caminho = os.path.join(os.path.dirname(__file__), "..", "lambda", "handler.py")
spec = importlib.util.spec_from_file_location("handler", caminho)
handler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(handler)


def evento(dados):
    return {"body": json.dumps(dados), "requestContext": {"http": {"method": "POST"}}}


LEAD_VALIDO = {
    "nome": "Maria Silva",
    "empresa": "Clínica Exemplo",
    "whatsapp": "(81) 99999-1234",
    "email": "maria@clinicaexemplo.com.br",
    "necessidade": "controle-de-acesso",
    "mensagem": "Quero acesso facial na recepção.",
    "consentimento": True,
    "segmento": "clinicas",
    "origem": "landing-clinicas",
    "site": "",
}


class TestHandler(unittest.TestCase):
    def setUp(self):
        mock_table.reset_mock()
        mock_sns.reset_mock()

    def test_lead_valido_grava_e_avisa(self):
        r = handler.lambda_handler(evento(LEAD_VALIDO), None)
        self.assertEqual(r["statusCode"], 201)
        mock_table.put_item.assert_called_once()
        item = mock_table.put_item.call_args.kwargs["Item"]
        self.assertEqual(item["whatsapp"], "81999991234")
        self.assertEqual(item["status"], "novo")
        self.assertTrue(item["lead_id"])
        mock_sns.publish.assert_called_once()
        self.assertEqual(r["headers"]["Access-Control-Allow-Origin"], "https://www.qualitecautomacao.com.br")

    def test_honeypot_nao_grava(self):
        dados = dict(LEAD_VALIDO, site="http://spam.example")
        r = handler.lambda_handler(evento(dados), None)
        self.assertEqual(r["statusCode"], 201)
        mock_table.put_item.assert_not_called()

    def test_sem_consentimento_recusa(self):
        dados = dict(LEAD_VALIDO, consentimento=False)
        r = handler.lambda_handler(evento(dados), None)
        self.assertEqual(r["statusCode"], 400)
        mock_table.put_item.assert_not_called()

    def test_campo_faltando_recusa(self):
        dados = dict(LEAD_VALIDO, email="")
        r = handler.lambda_handler(evento(dados), None)
        self.assertEqual(r["statusCode"], 400)

    def test_telefone_invalido_recusa(self):
        dados = dict(LEAD_VALIDO, whatsapp="123")
        r = handler.lambda_handler(evento(dados), None)
        self.assertEqual(r["statusCode"], 400)

    def test_json_invalido_recusa(self):
        r = handler.lambda_handler({"body": "não é json"}, None)
        self.assertEqual(r["statusCode"], 400)

    def test_lead_condominio_alarme_de_incendio(self):
        dados = dict(
            LEAD_VALIDO,
            empresa="Condomínio Exemplo",
            necessidade="alarme-de-incendio",
            segmento="condominios",
            origem="landing-condominios",
        )
        r = handler.lambda_handler(evento(dados), None)
        self.assertEqual(r["statusCode"], 201)
        item = mock_table.put_item.call_args.kwargs["Item"]
        self.assertEqual(item["segmento"], "condominios")
        self.assertEqual(item["necessidade"], "alarme-de-incendio")
        mock_sns.publish.assert_called_once()

    def test_lead_escritorio_suporte_a_ti(self):
        dados = dict(
            LEAD_VALIDO,
            empresa="Escritório Exemplo",
            necessidade="suporte-a-ti",
            segmento="escritorios",
            origem="landing-escritorios",
        )
        r = handler.lambda_handler(evento(dados), None)
        self.assertEqual(r["statusCode"], 201)
        item = mock_table.put_item.call_args.kwargs["Item"]
        self.assertEqual(item["segmento"], "escritorios")
        self.assertEqual(item["necessidade"], "suporte-a-ti")


    def test_lead_clinica_controle_de_ponto_facial(self):
        dados = dict(
            LEAD_VALIDO,
            necessidade="controle-de-ponto-facial",
            mensagem="Quero ponto facial para a equipe em turnos.",
        )
        r = handler.lambda_handler(evento(dados), None)
        self.assertEqual(r["statusCode"], 201)
        item = mock_table.put_item.call_args.kwargs["Item"]
        self.assertEqual(item["segmento"], "clinicas")
        self.assertEqual(item["necessidade"], "controle-de-ponto-facial")
        mock_sns.publish.assert_called_once()


if __name__ == "__main__":
    unittest.main()
