output "api_url" {
  description = "URL completa do formulário. Cole na constante API_URL da landing page."
  value       = "${aws_apigatewayv2_api.leads.api_endpoint}/leads"
}

output "tabela_leads" {
  description = "Nome da tabela DynamoDB onde os leads ficam guardados."
  value       = aws_dynamodb_table.leads.name
}

output "topico_avisos_arn" {
  description = "ARN do tópico SNS que avisa lead novo por e-mail."
  value       = aws_sns_topic.avisos.arn
}
