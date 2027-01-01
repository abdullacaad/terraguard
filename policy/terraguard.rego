package main

import future.keywords.contains
import future.keywords.if
import future.keywords.in

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

default required_tags := {"Project", "Environment", "ManagedBy"}

# Return resources that will be created or updated (skip deletes / no-ops).
active_changes contains rc if {
	some rc in input.resource_changes
	some action in rc.change.actions
	action in {"create", "update"}
}

# Detect prod environment from common plan signals (tags, variables, or name).
is_prod(rc) if {
	lower(rc.change.after.tags.Environment) == "prod"
}

is_prod(rc) if {
	lower(rc.change.after.tags_all.Environment) == "prod"
}

is_prod(rc) if {
	lower(input.variables.environment.value) == "prod"
}

is_prod(rc) if {
	contains(lower(rc.change.after.name), "prod")
}

# Collect all tags present on a resource (merges tags and tags_all).
resource_tags(rc) := merged if {
	after := object.get(rc.change, "after", {})
	tags := object.get(after, "tags", {})
	tags_all := object.get(after, "tags_all", {})
	merged := object.union(tags_all, tags)
}

# Return true if a matching public access block resource exists in the plan
# with all four flags enabled for the given bucket resource address/name.
has_full_public_access_block(bucket_rc) if {
	some block in input.resource_changes
	block.type == "aws_s3_bucket_public_access_block"
	some action in block.change.actions
	action in {"create", "update", "no-op"}
	after := block.change.after
	matches_bucket(block, bucket_rc)
	after.block_public_acls == true
	after.block_public_policy == true
	after.ignore_public_acls == true
	after.restrict_public_buckets == true
}

matches_bucket(resource_rc, bucket_rc) if {
	resource_rc.change.after.bucket == bucket_rc.change.after.bucket
	resource_rc.change.after.bucket != null
}

matches_bucket(resource_rc, bucket_rc) if {
	resource_rc.change.after.bucket == bucket_rc.change.after.id
	resource_rc.change.after.bucket != null
}

matches_bucket(resource_rc, bucket_rc) if {
	resource_rc.name == bucket_rc.name
	resource_rc.module_address == bucket_rc.module_address
}

# Return true if a matching S3 SSE configuration exists in the plan.
has_s3_encryption(bucket_rc) if {
	some sse in input.resource_changes
	sse.type == "aws_s3_bucket_server_side_encryption_configuration"
	some action in sse.change.actions
	action in {"create", "update", "no-op"}
	matches_bucket(sse, bucket_rc)
	count(object.get(sse.change.after, "rule", [])) > 0
}

# Inline server_side_encryption_configuration (legacy aws_s3_bucket attribute).
has_s3_encryption(bucket_rc) if {
	count(object.get(bucket_rc.change.after, "server_side_encryption_configuration", [])) > 0
}

# ---------------------------------------------------------------------------
# Policy 1: Deny public S3 buckets (public ACL or missing public access block)
# ---------------------------------------------------------------------------

public_acls := {"public-read", "public-read-write", "authenticated-read"}

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_s3_bucket_acl"
	acl := lower(object.get(rc.change.after, "acl", ""))
	acl in public_acls
	msg := sprintf("S3 public ACL denied on %s: acl=%q is not permitted", [rc.address, acl])
}

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_s3_bucket"
	acl := lower(object.get(rc.change.after, "acl", ""))
	acl in public_acls
	msg := sprintf("S3 public ACL denied on %s: acl=%q is not permitted", [rc.address, acl])
}

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_s3_bucket"
	not has_full_public_access_block(rc)
	msg := sprintf("S3 bucket %s must have an aws_s3_bucket_public_access_block with all four flags set to true", [rc.address])
}

# ---------------------------------------------------------------------------
# Policy 2: Deny security group ingress from 0.0.0.0/0
# ---------------------------------------------------------------------------

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_security_group"
	some rule in object.get(rc.change.after, "ingress", [])
	some cidr in object.get(rule, "cidr_blocks", [])
	cidr == "0.0.0.0/0"
	msg := sprintf("Security group %s allows unrestricted ingress from 0.0.0.0/0 (ports %v-%v)", [rc.address, rule.from_port, rule.to_port])
}

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_security_group_rule"
	rc.change.after.type == "ingress"
	some cidr in object.get(rc.change.after, "cidr_blocks", [])
	cidr == "0.0.0.0/0"
	msg := sprintf("Security group rule %s allows unrestricted ingress from 0.0.0.0/0", [rc.address])
}

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_vpc_security_group_ingress_rule"
	object.get(rc.change.after, "cidr_ipv4", "") == "0.0.0.0/0"
	msg := sprintf("VPC security group ingress rule %s allows unrestricted ingress from 0.0.0.0/0", [rc.address])
}

# ---------------------------------------------------------------------------
# Policy 3: Deny unencrypted S3 buckets and DynamoDB tables
# ---------------------------------------------------------------------------

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_s3_bucket"
	not has_s3_encryption(rc)
	msg := sprintf("S3 bucket %s must have server-side encryption configured", [rc.address])
}

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_dynamodb_table"
	sse := object.get(rc.change.after, "server_side_encryption", [])
	count(sse) == 0
	msg := sprintf("DynamoDB table %s must enable server_side_encryption", [rc.address])
}

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_dynamodb_table"
	some sse in object.get(rc.change.after, "server_side_encryption", [])
	object.get(sse, "enabled", false) != true
	msg := sprintf("DynamoDB table %s has server_side_encryption.enabled set to false", [rc.address])
}

# ---------------------------------------------------------------------------
# Policy 4: Deny missing required tags (Project, Environment, ManagedBy)
# ---------------------------------------------------------------------------

taggable_types := {
	"aws_s3_bucket",
	"aws_dynamodb_table",
	"aws_sqs_queue",
	"aws_cloudwatch_log_group",
	"aws_security_group",
	"aws_sns_topic",
	"aws_cloudwatch_metric_alarm",
}

deny contains msg if {
	some rc in active_changes
	rc.type in taggable_types
	tags := resource_tags(rc)
	some req in required_tags
	val := object.get(tags, req, "")
	trim_space(val) == ""
	msg := sprintf("Resource %s (%s) is missing required tag %q", [rc.address, rc.type, req])
}

# ---------------------------------------------------------------------------
# Policy 5: Deny DynamoDB tables without Point-in-Time Recovery (PITR)
# ---------------------------------------------------------------------------

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_dynamodb_table"
	pitr := object.get(rc.change.after, "point_in_time_recovery", [])
	count(pitr) == 0
	msg := sprintf("DynamoDB table %s must enable point_in_time_recovery", [rc.address])
}

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_dynamodb_table"
	some pitr in object.get(rc.change.after, "point_in_time_recovery", [])
	object.get(pitr, "enabled", false) != true
	msg := sprintf("DynamoDB table %s has point_in_time_recovery.enabled set to false", [rc.address])
}

# ---------------------------------------------------------------------------
# Policy 6: Deny SQS queues (non-DLQ) without a DLQ redrive policy
# ---------------------------------------------------------------------------

is_dlq(rc) if {
	name := lower(object.get(rc.change.after, "name", ""))
	contains(name, "dlq")
}

is_dlq(rc) if {
	contains(lower(rc.name), "dlq")
}

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_sqs_queue"
	not is_dlq(rc)
	rp := trim_space(sprintf("%v", [object.get(rc.change.after, "redrive_policy", "")]))
	rp == ""
	msg := sprintf("SQS queue %s must define a redrive_policy pointing to a DLQ", [rc.address])
}

# ---------------------------------------------------------------------------
# Policy 7: Deny CloudWatch log group retention < 14 days in prod
# ---------------------------------------------------------------------------

deny contains msg if {
	some rc in active_changes
	rc.type == "aws_cloudwatch_log_group"
	is_prod(rc)
	retention := object.get(rc.change.after, "retention_in_days", 0)
	retention < 14
	msg := sprintf("CloudWatch log group %s in prod must have retention_in_days >= 14 (got %v)", [rc.address, retention])
}
