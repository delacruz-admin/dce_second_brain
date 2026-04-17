# -----------------------------------------------------------------------------
# API Gateway Module — Outputs
# -----------------------------------------------------------------------------

output "api_url" {
  description = "Base URL of the deployed API Gateway stage"
  value       = aws_api_gateway_deployment.main.invoke_url
}

output "rest_api_id" {
  description = "ID of the REST API (needed by the auth module for the Cognito Authorizer)"
  value       = aws_api_gateway_rest_api.main.id
}

output "stage_name" {
  description = "Name of the deployed API Gateway stage"
  value       = aws_api_gateway_stage.main.stage_name
}
