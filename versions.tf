# Canonical version constraints. Each environment and module carries an identical
# copy, because Terraform only reads the files in the directory it runs in.
terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}
