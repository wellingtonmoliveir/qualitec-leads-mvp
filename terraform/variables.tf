variable "aws_region" {
  description = "Região da AWS. sa-east-1 (São Paulo) mantém os leads no Brasil."
  type        = string
  default     = "sa-east-1"
}

variable "alert_email" {
  description = "E-mail que recebe o aviso de lead novo. Sem valor padrão de propósito: preencha no terraform.tfvars."
  type        = string
}

variable "allowed_origin" {
  description = "Domínio autorizado a chamar a API pelo navegador (CORS)."
  type        = string
  default     = "https://www.qualitecautomacao.com.br"
}

variable "project_name" {
  description = "Prefixo dos nomes dos recursos criados."
  type        = string
  default     = "qualitec"
}
