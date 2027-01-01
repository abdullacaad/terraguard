output "vpc_id" {
  description = "VPC ID."
  value       = module.network.vpc_id
}

output "public_subnet_ids" {
  description = "Public subnet IDs."
  value       = module.network.public_subnet_ids
}

output "private_subnet_ids" {
  description = "Private subnet IDs."
  value       = module.network.private_subnet_ids
}

output "internet_gateway_id" {
  description = "Internet gateway ID."
  value       = module.network.internet_gateway_id
}

output "app_security_group_id" {
  description = "Application security group ID."
  value       = module.network.app_security_group_id
}

output "bucket_name" {
  description = "Artifacts bucket name."
  value       = module.app.bucket_name
}

output "table_name" {
  description = "DynamoDB table name."
  value       = module.app.table_name
}

output "queue_url" {
  description = "Main queue URL."
  value       = module.app.queue_url
}

output "queue_name" {
  description = "Main queue name."
  value       = module.app.queue_name
}

output "dlq_name" {
  description = "Dead-letter queue name."
  value       = module.app.dlq_name
}

output "log_group_name" {
  description = "Log group name."
  value       = module.app.log_group_name
}

output "sns_topic_arn" {
  description = "Alerts topic ARN."
  value       = module.observability.sns_topic_arn
}

output "alarm_names" {
  description = "CloudWatch alarm names."
  value       = module.observability.alarm_names
}
