package main

import future.keywords.contains
import future.keywords.if

base_tags := {
	"Project": "TerraGuard",
	"Environment": "dev",
	"ManagedBy": "Terraform",
}

prod_tags := {
	"Project": "TerraGuard",
	"Environment": "prod",
	"ManagedBy": "Terraform",
}

has_msg(msgs, substr) if {
	some m in msgs
	contains(m, substr)
}

# --- Policy 1: Public S3 ---

test_s3_public_acl_denied if {
	plan := {"resource_changes": [{
		"address": "aws_s3_bucket_acl.bad",
		"type": "aws_s3_bucket_acl",
		"name": "bad",
		"module_address": "",
		"change": {"actions": ["create"], "after": {"acl": "public-read"}},
	}]}
	msgs := deny with input as plan
	has_msg(msgs, "S3 public ACL denied")
}

test_s3_missing_public_access_block_denied if {
	plan := {"resource_changes": [
		{
			"address": "aws_s3_bucket.app",
			"type": "aws_s3_bucket",
			"name": "app",
			"module_address": "",
			"change": {"actions": ["create"], "after": {"bucket": "tg-app", "tags": base_tags}},
		},
		{
			"address": "aws_s3_bucket_server_side_encryption_configuration.app",
			"type": "aws_s3_bucket_server_side_encryption_configuration",
			"name": "app",
			"module_address": "",
			"change": {"actions": ["create"], "after": {"bucket": "tg-app", "rule": [{"apply_server_side_encryption_by_default": {"sse_algorithm": "AES256"}}]}},
		},
	]}
	msgs := deny with input as plan
	has_msg(msgs, "aws_s3_bucket_public_access_block")
}

test_s3_compliant_bucket_allowed if {
	plan := {"resource_changes": [
		{
			"address": "aws_s3_bucket.app",
			"type": "aws_s3_bucket",
			"name": "app",
			"module_address": "",
			"change": {"actions": ["create"], "after": {"bucket": "tg-app", "tags": base_tags}},
		},
		{
			"address": "aws_s3_bucket_public_access_block.app",
			"type": "aws_s3_bucket_public_access_block",
			"name": "app",
			"module_address": "",
			"change": {"actions": ["create"], "after": {
				"bucket": "tg-app",
				"block_public_acls": true,
				"block_public_policy": true,
				"ignore_public_acls": true,
				"restrict_public_buckets": true,
			}},
		},
		{
			"address": "aws_s3_bucket_server_side_encryption_configuration.app",
			"type": "aws_s3_bucket_server_side_encryption_configuration",
			"name": "app",
			"module_address": "",
			"change": {"actions": ["create"], "after": {
				"bucket": "tg-app",
				"rule": [{"apply_server_side_encryption_by_default": {"sse_algorithm": "AES256"}}],
			}},
		},
	]}
	msgs := deny with input as plan
	count(msgs) == 0
}

# --- Policy 2: Security group ingress 0.0.0.0/0 ---

test_sg_open_ingress_denied if {
	plan := {"resource_changes": [{
		"address": "aws_security_group.web",
		"type": "aws_security_group",
		"name": "web",
		"module_address": "",
		"change": {"actions": ["create"], "after": {
			"tags": base_tags,
			"ingress": [{"from_port": 22, "to_port": 22, "cidr_blocks": ["0.0.0.0/0"]}],
		}},
	}]}
	msgs := deny with input as plan
	has_msg(msgs, "0.0.0.0/0")
}

test_sg_private_ingress_allowed if {
	plan := {"resource_changes": [{
		"address": "aws_security_group.web",
		"type": "aws_security_group",
		"name": "web",
		"module_address": "",
		"change": {"actions": ["create"], "after": {
			"tags": base_tags,
			"ingress": [{"from_port": 443, "to_port": 443, "cidr_blocks": ["10.0.0.0/16"]}],
		}},
	}]}
	msgs := deny with input as plan
	count(msgs) == 0
}

# --- Policy 3: Unencrypted S3 / DynamoDB ---

test_s3_unencrypted_denied if {
	plan := {"resource_changes": [
		{
			"address": "aws_s3_bucket.raw",
			"type": "aws_s3_bucket",
			"name": "raw",
			"module_address": "",
			"change": {"actions": ["create"], "after": {"bucket": "tg-raw", "tags": base_tags}},
		},
		{
			"address": "aws_s3_bucket_public_access_block.raw",
			"type": "aws_s3_bucket_public_access_block",
			"name": "raw",
			"module_address": "",
			"change": {"actions": ["create"], "after": {
				"bucket": "tg-raw",
				"block_public_acls": true,
				"block_public_policy": true,
				"ignore_public_acls": true,
				"restrict_public_buckets": true,
			}},
		},
	]}
	msgs := deny with input as plan
	has_msg(msgs, "server-side encryption")
}

test_dynamodb_unencrypted_denied if {
	plan := {"resource_changes": [{
		"address": "aws_dynamodb_table.items",
		"type": "aws_dynamodb_table",
		"name": "items",
		"module_address": "",
		"change": {"actions": ["create"], "after": {
			"tags": base_tags,
			"point_in_time_recovery": [{"enabled": true}],
		}},
	}]}
	msgs := deny with input as plan
	has_msg(msgs, "server_side_encryption")
}

# --- Policy 4: Missing required tags ---

test_missing_tags_denied if {
	plan := {"resource_changes": [{
		"address": "aws_sns_topic.alerts",
		"type": "aws_sns_topic",
		"name": "alerts",
		"module_address": "",
		"change": {"actions": ["create"], "after": {"tags": {"Project": "TerraGuard"}}},
	}]}
	msgs := deny with input as plan
	has_msg(msgs, "missing required tag")
	has_msg(msgs, "missing required tag")
}

test_all_required_tags_allowed if {
	plan := {"resource_changes": [{
		"address": "aws_sns_topic.alerts",
		"type": "aws_sns_topic",
		"name": "alerts",
		"module_address": "",
		"change": {"actions": ["create"], "after": {"tags": base_tags}},
	}]}
	msgs := deny with input as plan
	count(msgs) == 0
}

# --- Policy 5: DynamoDB without PITR ---

test_dynamodb_without_pitr_denied if {
	plan := {"resource_changes": [{
		"address": "aws_dynamodb_table.items",
		"type": "aws_dynamodb_table",
		"name": "items",
		"module_address": "",
		"change": {"actions": ["create"], "after": {
			"tags": base_tags,
			"server_side_encryption": [{"enabled": true}],
			"point_in_time_recovery": [{"enabled": false}],
		}},
	}]}
	msgs := deny with input as plan
	has_msg(msgs, "point_in_time_recovery")
}

test_dynamodb_compliant_allowed if {
	plan := {"resource_changes": [{
		"address": "aws_dynamodb_table.items",
		"type": "aws_dynamodb_table",
		"name": "items",
		"module_address": "",
		"change": {"actions": ["create"], "after": {
			"tags": base_tags,
			"server_side_encryption": [{"enabled": true}],
			"point_in_time_recovery": [{"enabled": true}],
		}},
	}]}
	msgs := deny with input as plan
	count(msgs) == 0
}

# --- Policy 6: SQS without DLQ redrive ---

test_sqs_without_redrive_denied if {
	plan := {"resource_changes": [{
		"address": "aws_sqs_queue.jobs",
		"type": "aws_sqs_queue",
		"name": "jobs",
		"module_address": "",
		"change": {"actions": ["create"], "after": {"name": "tg-jobs", "tags": base_tags}},
	}]}
	msgs := deny with input as plan
	has_msg(msgs, "redrive_policy")
}

test_sqs_with_redrive_and_dlq_allowed if {
	plan := {"resource_changes": [
		{
			"address": "aws_sqs_queue.jobs",
			"type": "aws_sqs_queue",
			"name": "jobs",
			"module_address": "",
			"change": {"actions": ["create"], "after": {
				"name": "tg-jobs",
				"redrive_policy": "{\"deadLetterTargetArn\":\"arn:aws:sqs:us-east-1:000000000000:tg-jobs-dlq\",\"maxReceiveCount\":5}",
				"tags": base_tags,
			}},
		},
		{
			"address": "aws_sqs_queue.jobs_dlq",
			"type": "aws_sqs_queue",
			"name": "jobs_dlq",
			"module_address": "",
			"change": {"actions": ["create"], "after": {"name": "tg-jobs-dlq", "tags": base_tags}},
		},
	]}
	msgs := deny with input as plan
	count(msgs) == 0
}

# --- Policy 7: CloudWatch log group retention < 14 days in prod ---

test_log_group_short_retention_prod_denied if {
	plan := {"resource_changes": [{
		"address": "aws_cloudwatch_log_group.app",
		"type": "aws_cloudwatch_log_group",
		"name": "app",
		"module_address": "",
		"change": {"actions": ["create"], "after": {
			"name": "/terraguard/prod/app",
			"retention_in_days": 7,
			"tags": prod_tags,
		}},
	}]}
	msgs := deny with input as plan
	has_msg(msgs, "retention_in_days >= 14")
}

test_log_group_short_retention_dev_allowed if {
	plan := {"resource_changes": [{
		"address": "aws_cloudwatch_log_group.app",
		"type": "aws_cloudwatch_log_group",
		"name": "app",
		"module_address": "",
		"change": {"actions": ["create"], "after": {
			"name": "/terraguard/dev/app",
			"retention_in_days": 7,
			"tags": base_tags,
		}},
	}]}
	msgs := deny with input as plan
	count(msgs) == 0
}

test_log_group_14_days_prod_allowed if {
	plan := {"resource_changes": [{
		"address": "aws_cloudwatch_log_group.app",
		"type": "aws_cloudwatch_log_group",
		"name": "app",
		"module_address": "",
		"change": {"actions": ["create"], "after": {
			"name": "/terraguard/prod/app",
			"retention_in_days": 14,
			"tags": prod_tags,
		}},
	}]}
	msgs := deny with input as plan
	count(msgs) == 0
}
