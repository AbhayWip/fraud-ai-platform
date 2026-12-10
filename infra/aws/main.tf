terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

variable "aws_region" { type = string; default = "ap-south-1" }
variable "repository_name" { type = string; default = "transaction-fraud-ai" }

provider "aws" { region = var.aws_region }

resource "aws_ecr_repository" "fraud_ai" {
  name                 = var.repository_name
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
  encryption_configuration { encryption_type = "AES256" }
}

output "ecr_repository_url" { value = aws_ecr_repository.fraud_ai.repository_url }
