output "api_url" {
  description = "Base URL of the HTTP API."
  value       = aws_apigatewayv2_api.http.api_endpoint
}

output "data_bucket" {
  description = "S3 bucket that receives raw CSV uploads."
  value       = aws_s3_bucket.data.bucket
}

output "orders_table" {
  value = aws_dynamodb_table.orders.name
}

output "daily_stats_table" {
  value = aws_dynamodb_table.daily_stats.name
}

output "processor_dlq_url" {
  value = aws_sqs_queue.processor_dlq.url
}
