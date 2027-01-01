output "sns_topic_arn" {
  description = "ARN of the alerts topic."
  value       = aws_sns_topic.alerts.arn
}

output "alarm_names" {
  description = "Names of all CloudWatch alarms."
  value = concat(
    [aws_cloudwatch_metric_alarm.queue_depth.alarm_name, aws_cloudwatch_metric_alarm.dlq_depth.alarm_name],
    [for a in aws_cloudwatch_metric_alarm.dynamodb_throttles : a.alarm_name],
  )
}
