# -----------------------------------------------------------------------------
# Compute Module — Outputs
# -----------------------------------------------------------------------------

# Ingest Lambda
output "ingest_function_arn" {
  description = "ARN of the Ingest Lambda function"
  value       = aws_lambda_function.ingest.arn
}

output "ingest_invoke_arn" {
  description = "Invoke ARN of the Ingest Lambda function (for API Gateway integration)"
  value       = aws_lambda_function.ingest.invoke_arn
}

output "ingest_function_name" {
  description = "Name of the Ingest Lambda function"
  value       = aws_lambda_function.ingest.function_name
}

# Query Lambda
output "query_function_arn" {
  description = "ARN of the Query Lambda function"
  value       = aws_lambda_function.query.arn
}

output "query_invoke_arn" {
  description = "Invoke ARN of the Query Lambda function (for API Gateway integration)"
  value       = aws_lambda_function.query.invoke_arn
}

output "query_function_name" {
  description = "Name of the Query Lambda function"
  value       = aws_lambda_function.query.function_name
}

# Lint Lambda
output "lint_function_arn" {
  description = "ARN of the Lint Lambda function"
  value       = aws_lambda_function.lint.arn
}

output "lint_invoke_arn" {
  description = "Invoke ARN of the Lint Lambda function (for API Gateway integration)"
  value       = aws_lambda_function.lint.invoke_arn
}

output "lint_function_name" {
  description = "Name of the Lint Lambda function"
  value       = aws_lambda_function.lint.function_name
}
