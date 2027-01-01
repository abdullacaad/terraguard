locals {
  name_prefix = "terraguard-${var.environment}"

  tags = {
    Project     = "TerraGuard"
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
}

module "network" {
  source = "../../modules/network"

  environment          = var.environment
  name_prefix          = local.name_prefix
  vpc_cidr             = var.vpc_cidr
  availability_zones   = var.availability_zones
  public_subnet_cidrs  = var.public_subnet_cidrs
  private_subnet_cidrs = var.private_subnet_cidrs
  enable_http_ingress  = var.enable_http_ingress
  tags                 = local.tags
}

module "app" {
  source = "../../modules/app"

  environment         = var.environment
  name_prefix         = local.name_prefix
  bucket_suffix       = var.bucket_suffix
  log_retention_days  = var.log_retention_days
  deletion_protection = var.deletion_protection
  tags                = local.tags
}

module "observability" {
  source = "../../modules/observability"

  environment           = var.environment
  name_prefix           = local.name_prefix
  queue_name            = module.app.queue_name
  dlq_name              = module.app.dlq_name
  table_name            = module.app.table_name
  queue_depth_threshold = var.queue_depth_threshold
  tags                  = local.tags
}
