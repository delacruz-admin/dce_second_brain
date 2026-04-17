# -----------------------------------------------------------------------------
# API Gateway Module
# Defines the REST API, resources, methods, Lambda integrations, CORS, and
# deployment for the Second Brain platform.
# -----------------------------------------------------------------------------

locals {
  cors_headers = {
    "method.response.header.Access-Control-Allow-Headers" = "'Content-Type,Authorization'"
    "method.response.header.Access-Control-Allow-Methods" = "'GET,POST,OPTIONS'"
    "method.response.header.Access-Control-Allow-Origin"  = "'*'"
  }
}

# -----------------------------------------------------------------------------
# REST API
# -----------------------------------------------------------------------------
resource "aws_api_gateway_rest_api" "main" {
  name        = "${var.project_name}-${var.environment}-api"
  description = "Second Brain REST API"

  endpoint_configuration {
    types = ["REGIONAL"]
  }

  tags = {
    Component = "api"
  }
}

# =============================================================================
# RESOURCES — build the URL tree
# =============================================================================

# /sources
resource "aws_api_gateway_resource" "sources" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_rest_api.main.root_resource_id
  path_part   = "sources"
}

# /sources/upload
resource "aws_api_gateway_resource" "sources_upload" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.sources.id
  path_part   = "upload"
}

# /sources/{sourceId}
resource "aws_api_gateway_resource" "sources_sourceId" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.sources.id
  path_part   = "{sourceId}"
}

# /sources/{sourceId}/ingest
resource "aws_api_gateway_resource" "sources_sourceId_ingest" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.sources_sourceId.id
  path_part   = "ingest"
}

# /wiki
resource "aws_api_gateway_resource" "wiki" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_rest_api.main.root_resource_id
  path_part   = "wiki"
}

# /wiki/index
resource "aws_api_gateway_resource" "wiki_index" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.wiki.id
  path_part   = "index"
}

# /wiki/pages
resource "aws_api_gateway_resource" "wiki_pages" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.wiki.id
  path_part   = "pages"
}

# /wiki/pages/{type}
resource "aws_api_gateway_resource" "wiki_pages_type" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.wiki_pages.id
  path_part   = "{type}"
}

# /wiki/pages/{type}/{slug}
resource "aws_api_gateway_resource" "wiki_pages_type_slug" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.wiki_pages_type.id
  path_part   = "{slug}"
}

# /wiki/search
resource "aws_api_gateway_resource" "wiki_search" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.wiki.id
  path_part   = "search"
}

# /wiki/query
resource "aws_api_gateway_resource" "wiki_query" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.wiki.id
  path_part   = "query"
}

# /wiki/synthesis
resource "aws_api_gateway_resource" "wiki_synthesis" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.wiki.id
  path_part   = "synthesis"
}

# /wiki/lint
resource "aws_api_gateway_resource" "wiki_lint" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.wiki.id
  path_part   = "lint"
}

# /logs
resource "aws_api_gateway_resource" "logs" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_rest_api.main.root_resource_id
  path_part   = "logs"
}

# =============================================================================
# METHODS + INTEGRATIONS — one block per endpoint
# =============================================================================

# ---------------------------------------------------------------------------
# POST /sources/upload → Ingest Lambda
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "sources_upload_post" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.sources_upload.id
  http_method   = "POST"
  authorization = "COGNITO_USER_POOLS"
  authorizer_id = var.authorizer_id
}

resource "aws_api_gateway_integration" "sources_upload_post" {
  rest_api_id             = aws_api_gateway_rest_api.main.id
  resource_id             = aws_api_gateway_resource.sources_upload.id
  http_method             = aws_api_gateway_method.sources_upload_post.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = var.ingest_invoke_arn
}

# ---------------------------------------------------------------------------
# POST /sources/{sourceId}/ingest → Ingest Lambda
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "sources_sourceId_ingest_post" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.sources_sourceId_ingest.id
  http_method   = "POST"
  authorization = "COGNITO_USER_POOLS"
  authorizer_id = var.authorizer_id
}

resource "aws_api_gateway_integration" "sources_sourceId_ingest_post" {
  rest_api_id             = aws_api_gateway_rest_api.main.id
  resource_id             = aws_api_gateway_resource.sources_sourceId_ingest.id
  http_method             = aws_api_gateway_method.sources_sourceId_ingest_post.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = var.ingest_invoke_arn
}

# ---------------------------------------------------------------------------
# GET /wiki/index → Query Lambda
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_index_get" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_index.id
  http_method   = "GET"
  authorization = "COGNITO_USER_POOLS"
  authorizer_id = var.authorizer_id
}

resource "aws_api_gateway_integration" "wiki_index_get" {
  rest_api_id             = aws_api_gateway_rest_api.main.id
  resource_id             = aws_api_gateway_resource.wiki_index.id
  http_method             = aws_api_gateway_method.wiki_index_get.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = var.query_invoke_arn
}

# ---------------------------------------------------------------------------
# GET /wiki/pages/{type}/{slug} → Query Lambda
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_pages_type_slug_get" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_pages_type_slug.id
  http_method   = "GET"
  authorization = "COGNITO_USER_POOLS"
  authorizer_id = var.authorizer_id
}

resource "aws_api_gateway_integration" "wiki_pages_type_slug_get" {
  rest_api_id             = aws_api_gateway_rest_api.main.id
  resource_id             = aws_api_gateway_resource.wiki_pages_type_slug.id
  http_method             = aws_api_gateway_method.wiki_pages_type_slug_get.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = var.query_invoke_arn
}

# ---------------------------------------------------------------------------
# GET /wiki/search → Query Lambda
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_search_get" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_search.id
  http_method   = "GET"
  authorization = "COGNITO_USER_POOLS"
  authorizer_id = var.authorizer_id
}

resource "aws_api_gateway_integration" "wiki_search_get" {
  rest_api_id             = aws_api_gateway_rest_api.main.id
  resource_id             = aws_api_gateway_resource.wiki_search.id
  http_method             = aws_api_gateway_method.wiki_search_get.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = var.query_invoke_arn
}

# ---------------------------------------------------------------------------
# POST /wiki/query → Query Lambda
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_query_post" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_query.id
  http_method   = "POST"
  authorization = "COGNITO_USER_POOLS"
  authorizer_id = var.authorizer_id
}

resource "aws_api_gateway_integration" "wiki_query_post" {
  rest_api_id             = aws_api_gateway_rest_api.main.id
  resource_id             = aws_api_gateway_resource.wiki_query.id
  http_method             = aws_api_gateway_method.wiki_query_post.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = var.query_invoke_arn
}

# ---------------------------------------------------------------------------
# POST /wiki/synthesis → Ingest Lambda
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_synthesis_post" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_synthesis.id
  http_method   = "POST"
  authorization = "COGNITO_USER_POOLS"
  authorizer_id = var.authorizer_id
}

resource "aws_api_gateway_integration" "wiki_synthesis_post" {
  rest_api_id             = aws_api_gateway_rest_api.main.id
  resource_id             = aws_api_gateway_resource.wiki_synthesis.id
  http_method             = aws_api_gateway_method.wiki_synthesis_post.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = var.ingest_invoke_arn
}

# ---------------------------------------------------------------------------
# POST /wiki/lint → Lint Lambda
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_lint_post" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_lint.id
  http_method   = "POST"
  authorization = "COGNITO_USER_POOLS"
  authorizer_id = var.authorizer_id
}

resource "aws_api_gateway_integration" "wiki_lint_post" {
  rest_api_id             = aws_api_gateway_rest_api.main.id
  resource_id             = aws_api_gateway_resource.wiki_lint.id
  http_method             = aws_api_gateway_method.wiki_lint_post.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = var.lint_invoke_arn
}

# ---------------------------------------------------------------------------
# GET /logs → Query Lambda
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "logs_get" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.logs.id
  http_method   = "GET"
  authorization = "COGNITO_USER_POOLS"
  authorizer_id = var.authorizer_id
}

resource "aws_api_gateway_integration" "logs_get" {
  rest_api_id             = aws_api_gateway_rest_api.main.id
  resource_id             = aws_api_gateway_resource.logs.id
  http_method             = aws_api_gateway_method.logs_get.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = var.query_invoke_arn
}

# =============================================================================
# CORS — OPTIONS methods (no auth) with MOCK integration
# =============================================================================

# ---------------------------------------------------------------------------
# OPTIONS /sources/upload
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "sources_upload_options" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.sources_upload.id
  http_method   = "OPTIONS"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "sources_upload_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.sources_upload.id
  http_method = aws_api_gateway_method.sources_upload_options.http_method
  type        = "MOCK"

  request_templates = {
    "application/json" = "{\"statusCode\": 200}"
  }
}

resource "aws_api_gateway_method_response" "sources_upload_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.sources_upload.id
  http_method = aws_api_gateway_method.sources_upload_options.http_method
  status_code = "200"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Headers" = true
    "method.response.header.Access-Control-Allow-Methods" = true
    "method.response.header.Access-Control-Allow-Origin"  = true
  }

  response_models = {
    "application/json" = "Empty"
  }
}

resource "aws_api_gateway_integration_response" "sources_upload_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.sources_upload.id
  http_method = aws_api_gateway_method.sources_upload_options.http_method
  status_code = aws_api_gateway_method_response.sources_upload_options.status_code

  response_parameters = local.cors_headers
}

# ---------------------------------------------------------------------------
# OPTIONS /sources/{sourceId}/ingest
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "sources_sourceId_ingest_options" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.sources_sourceId_ingest.id
  http_method   = "OPTIONS"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "sources_sourceId_ingest_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.sources_sourceId_ingest.id
  http_method = aws_api_gateway_method.sources_sourceId_ingest_options.http_method
  type        = "MOCK"

  request_templates = {
    "application/json" = "{\"statusCode\": 200}"
  }
}

resource "aws_api_gateway_method_response" "sources_sourceId_ingest_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.sources_sourceId_ingest.id
  http_method = aws_api_gateway_method.sources_sourceId_ingest_options.http_method
  status_code = "200"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Headers" = true
    "method.response.header.Access-Control-Allow-Methods" = true
    "method.response.header.Access-Control-Allow-Origin"  = true
  }

  response_models = {
    "application/json" = "Empty"
  }
}

resource "aws_api_gateway_integration_response" "sources_sourceId_ingest_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.sources_sourceId_ingest.id
  http_method = aws_api_gateway_method.sources_sourceId_ingest_options.http_method
  status_code = aws_api_gateway_method_response.sources_sourceId_ingest_options.status_code

  response_parameters = local.cors_headers
}

# ---------------------------------------------------------------------------
# OPTIONS /wiki/index
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_index_options" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_index.id
  http_method   = "OPTIONS"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "wiki_index_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_index.id
  http_method = aws_api_gateway_method.wiki_index_options.http_method
  type        = "MOCK"

  request_templates = {
    "application/json" = "{\"statusCode\": 200}"
  }
}

resource "aws_api_gateway_method_response" "wiki_index_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_index.id
  http_method = aws_api_gateway_method.wiki_index_options.http_method
  status_code = "200"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Headers" = true
    "method.response.header.Access-Control-Allow-Methods" = true
    "method.response.header.Access-Control-Allow-Origin"  = true
  }

  response_models = {
    "application/json" = "Empty"
  }
}

resource "aws_api_gateway_integration_response" "wiki_index_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_index.id
  http_method = aws_api_gateway_method.wiki_index_options.http_method
  status_code = aws_api_gateway_method_response.wiki_index_options.status_code

  response_parameters = local.cors_headers
}

# ---------------------------------------------------------------------------
# OPTIONS /wiki/pages/{type}/{slug}
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_pages_type_slug_options" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_pages_type_slug.id
  http_method   = "OPTIONS"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "wiki_pages_type_slug_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_pages_type_slug.id
  http_method = aws_api_gateway_method.wiki_pages_type_slug_options.http_method
  type        = "MOCK"

  request_templates = {
    "application/json" = "{\"statusCode\": 200}"
  }
}

resource "aws_api_gateway_method_response" "wiki_pages_type_slug_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_pages_type_slug.id
  http_method = aws_api_gateway_method.wiki_pages_type_slug_options.http_method
  status_code = "200"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Headers" = true
    "method.response.header.Access-Control-Allow-Methods" = true
    "method.response.header.Access-Control-Allow-Origin"  = true
  }

  response_models = {
    "application/json" = "Empty"
  }
}

resource "aws_api_gateway_integration_response" "wiki_pages_type_slug_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_pages_type_slug.id
  http_method = aws_api_gateway_method.wiki_pages_type_slug_options.http_method
  status_code = aws_api_gateway_method_response.wiki_pages_type_slug_options.status_code

  response_parameters = local.cors_headers
}

# ---------------------------------------------------------------------------
# OPTIONS /wiki/search
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_search_options" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_search.id
  http_method   = "OPTIONS"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "wiki_search_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_search.id
  http_method = aws_api_gateway_method.wiki_search_options.http_method
  type        = "MOCK"

  request_templates = {
    "application/json" = "{\"statusCode\": 200}"
  }
}

resource "aws_api_gateway_method_response" "wiki_search_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_search.id
  http_method = aws_api_gateway_method.wiki_search_options.http_method
  status_code = "200"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Headers" = true
    "method.response.header.Access-Control-Allow-Methods" = true
    "method.response.header.Access-Control-Allow-Origin"  = true
  }

  response_models = {
    "application/json" = "Empty"
  }
}

resource "aws_api_gateway_integration_response" "wiki_search_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_search.id
  http_method = aws_api_gateway_method.wiki_search_options.http_method
  status_code = aws_api_gateway_method_response.wiki_search_options.status_code

  response_parameters = local.cors_headers
}

# ---------------------------------------------------------------------------
# OPTIONS /wiki/query
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_query_options" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_query.id
  http_method   = "OPTIONS"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "wiki_query_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_query.id
  http_method = aws_api_gateway_method.wiki_query_options.http_method
  type        = "MOCK"

  request_templates = {
    "application/json" = "{\"statusCode\": 200}"
  }
}

resource "aws_api_gateway_method_response" "wiki_query_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_query.id
  http_method = aws_api_gateway_method.wiki_query_options.http_method
  status_code = "200"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Headers" = true
    "method.response.header.Access-Control-Allow-Methods" = true
    "method.response.header.Access-Control-Allow-Origin"  = true
  }

  response_models = {
    "application/json" = "Empty"
  }
}

resource "aws_api_gateway_integration_response" "wiki_query_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_query.id
  http_method = aws_api_gateway_method.wiki_query_options.http_method
  status_code = aws_api_gateway_method_response.wiki_query_options.status_code

  response_parameters = local.cors_headers
}

# ---------------------------------------------------------------------------
# OPTIONS /wiki/synthesis
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_synthesis_options" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_synthesis.id
  http_method   = "OPTIONS"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "wiki_synthesis_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_synthesis.id
  http_method = aws_api_gateway_method.wiki_synthesis_options.http_method
  type        = "MOCK"

  request_templates = {
    "application/json" = "{\"statusCode\": 200}"
  }
}

resource "aws_api_gateway_method_response" "wiki_synthesis_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_synthesis.id
  http_method = aws_api_gateway_method.wiki_synthesis_options.http_method
  status_code = "200"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Headers" = true
    "method.response.header.Access-Control-Allow-Methods" = true
    "method.response.header.Access-Control-Allow-Origin"  = true
  }

  response_models = {
    "application/json" = "Empty"
  }
}

resource "aws_api_gateway_integration_response" "wiki_synthesis_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_synthesis.id
  http_method = aws_api_gateway_method.wiki_synthesis_options.http_method
  status_code = aws_api_gateway_method_response.wiki_synthesis_options.status_code

  response_parameters = local.cors_headers
}

# ---------------------------------------------------------------------------
# OPTIONS /wiki/lint
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "wiki_lint_options" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.wiki_lint.id
  http_method   = "OPTIONS"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "wiki_lint_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_lint.id
  http_method = aws_api_gateway_method.wiki_lint_options.http_method
  type        = "MOCK"

  request_templates = {
    "application/json" = "{\"statusCode\": 200}"
  }
}

resource "aws_api_gateway_method_response" "wiki_lint_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_lint.id
  http_method = aws_api_gateway_method.wiki_lint_options.http_method
  status_code = "200"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Headers" = true
    "method.response.header.Access-Control-Allow-Methods" = true
    "method.response.header.Access-Control-Allow-Origin"  = true
  }

  response_models = {
    "application/json" = "Empty"
  }
}

resource "aws_api_gateway_integration_response" "wiki_lint_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.wiki_lint.id
  http_method = aws_api_gateway_method.wiki_lint_options.http_method
  status_code = aws_api_gateway_method_response.wiki_lint_options.status_code

  response_parameters = local.cors_headers
}

# ---------------------------------------------------------------------------
# OPTIONS /logs
# ---------------------------------------------------------------------------
resource "aws_api_gateway_method" "logs_options" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.logs.id
  http_method   = "OPTIONS"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "logs_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.logs.id
  http_method = aws_api_gateway_method.logs_options.http_method
  type        = "MOCK"

  request_templates = {
    "application/json" = "{\"statusCode\": 200}"
  }
}

resource "aws_api_gateway_method_response" "logs_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.logs.id
  http_method = aws_api_gateway_method.logs_options.http_method
  status_code = "200"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Headers" = true
    "method.response.header.Access-Control-Allow-Methods" = true
    "method.response.header.Access-Control-Allow-Origin"  = true
  }

  response_models = {
    "application/json" = "Empty"
  }
}

resource "aws_api_gateway_integration_response" "logs_options" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  resource_id = aws_api_gateway_resource.logs.id
  http_method = aws_api_gateway_method.logs_options.http_method
  status_code = aws_api_gateway_method_response.logs_options.status_code

  response_parameters = local.cors_headers
}

# =============================================================================
# LAMBDA PERMISSIONS — allow API Gateway to invoke each Lambda
# =============================================================================

resource "aws_lambda_permission" "apigw_ingest" {
  statement_id  = "AllowAPIGatewayInvokeIngest"
  action        = "lambda:InvokeFunction"
  function_name = var.ingest_function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.main.execution_arn}/*/*"
}

resource "aws_lambda_permission" "apigw_query" {
  statement_id  = "AllowAPIGatewayInvokeQuery"
  action        = "lambda:InvokeFunction"
  function_name = var.query_function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.main.execution_arn}/*/*"
}

resource "aws_lambda_permission" "apigw_lint" {
  statement_id  = "AllowAPIGatewayInvokeLint"
  action        = "lambda:InvokeFunction"
  function_name = var.lint_function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.main.execution_arn}/*/*"
}

# =============================================================================
# DEPLOYMENT + STAGE
# =============================================================================

resource "aws_api_gateway_deployment" "main" {
  rest_api_id = aws_api_gateway_rest_api.main.id

  # Redeploy whenever any method or integration changes
  triggers = {
    redeployment = sha1(jsonencode([
      # Methods
      aws_api_gateway_method.sources_upload_post.id,
      aws_api_gateway_method.sources_sourceId_ingest_post.id,
      aws_api_gateway_method.wiki_index_get.id,
      aws_api_gateway_method.wiki_pages_type_slug_get.id,
      aws_api_gateway_method.wiki_search_get.id,
      aws_api_gateway_method.wiki_query_post.id,
      aws_api_gateway_method.wiki_synthesis_post.id,
      aws_api_gateway_method.wiki_lint_post.id,
      aws_api_gateway_method.logs_get.id,
      # Integrations
      aws_api_gateway_integration.sources_upload_post.id,
      aws_api_gateway_integration.sources_sourceId_ingest_post.id,
      aws_api_gateway_integration.wiki_index_get.id,
      aws_api_gateway_integration.wiki_pages_type_slug_get.id,
      aws_api_gateway_integration.wiki_search_get.id,
      aws_api_gateway_integration.wiki_query_post.id,
      aws_api_gateway_integration.wiki_synthesis_post.id,
      aws_api_gateway_integration.wiki_lint_post.id,
      aws_api_gateway_integration.logs_get.id,
      # OPTIONS methods
      aws_api_gateway_method.sources_upload_options.id,
      aws_api_gateway_method.sources_sourceId_ingest_options.id,
      aws_api_gateway_method.wiki_index_options.id,
      aws_api_gateway_method.wiki_pages_type_slug_options.id,
      aws_api_gateway_method.wiki_search_options.id,
      aws_api_gateway_method.wiki_query_options.id,
      aws_api_gateway_method.wiki_synthesis_options.id,
      aws_api_gateway_method.wiki_lint_options.id,
      aws_api_gateway_method.logs_options.id,
    ]))
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_api_gateway_stage" "main" {
  deployment_id = aws_api_gateway_deployment.main.id
  rest_api_id   = aws_api_gateway_rest_api.main.id
  stage_name    = var.environment

  tags = {
    Component = "api"
  }
}
