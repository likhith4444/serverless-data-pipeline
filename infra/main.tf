data "aws_caller_identity" "current" {}

locals {
  name        = "${var.project_name}-${var.environment}"
  bucket_name = "${local.name}-data-${data.aws_caller_identity.current.account_id}"

  lambda_env = {
    DATA_BUCKET       = aws_s3_bucket.data.bucket
    ORDERS_TABLE      = aws_dynamodb_table.orders.name
    STATS_TABLE       = aws_dynamodb_table.daily_stats.name
    RAW_PREFIX        = "raw/"
    QUARANTINE_PREFIX = "quarantine/"
  }
}
