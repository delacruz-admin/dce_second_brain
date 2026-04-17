# -----------------------------------------------------------------------------
# Compute Module
# Defines Lambda functions (Ingest, Query, Lint) and least-privilege IAM roles.
# -----------------------------------------------------------------------------

locals {
  lambda_env_vars = {
    METADATA_TABLE      = var.metadata_table_name
    RAW_BUCKET          = var.raw_bucket_name
    WIKI_BUCKET         = var.wiki_bucket_name
    MODEL_ID            = var.model_id
    MAX_FILE_SIZE_MB    = tostring(var.max_file_size_mb)
    STALE_THRESHOLD_DAYS = tostring(var.stale_threshold_days)
  }
}

# -----------------------------------------------------------------------------
# Dummy deployment package — placeholder zip for local-only development
# -----------------------------------------------------------------------------
data "archive_file" "ingest" {
  type        = "zip"
  source_dir  = "${path.root}/../functions/ingest"
  output_path = "${path.root}/../.build/ingest.zip"
}

data "archive_file" "query" {
  type        = "zip"
  source_dir  = "${path.root}/../functions/query"
  output_path = "${path.root}/../.build/query.zip"
}

data "archive_file" "lint" {
  type        = "zip"
  source_dir  = "${path.root}/../functions/lint"
  output_path = "${path.root}/../.build/lint.zip"
}

# =============================================================================
# IAM — Ingest Lambda Execution Role
# Permissions: S3 read/write (Raw + Wiki), DynamoDB read/write, Bedrock Invoke
# =============================================================================
resource "aws_iam_role" "ingest" {
  name = "${var.project_name}-ingest-role-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Component = "compute"
  }
}

resource "aws_iam_role_policy" "ingest" {
  name = "${var.project_name}-ingest-policy-${var.environment}"
  role = aws_iam_role.ingest.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "CloudWatchLogs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:*:*"
      },
      {
        Sid    = "S3RawReadWrite"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:ListBucket"
        ]
        Resource = [
          var.raw_bucket_arn,
          "${var.raw_bucket_arn}/*"
        ]
      },
      {
        Sid    = "S3WikiReadWrite"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:ListBucket"
        ]
        Resource = [
          var.wiki_bucket_arn,
          "${var.wiki_bucket_arn}/*"
        ]
      },
      {
        Sid    = "DynamoDBReadWrite"
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:DeleteItem",
          "dynamodb:Query",
          "dynamodb:Scan"
        ]
        Resource = [
          var.metadata_table_arn,
          "${var.metadata_table_arn}/index/*"
        ]
      },
      {
        Sid    = "BedrockInvoke"
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel"
        ]
        Resource = "*"
      }
    ]
  })
}

# =============================================================================
# IAM — Query Lambda Execution Role
# Permissions: S3 read (Wiki), DynamoDB read/write, Bedrock Invoke
# =============================================================================
resource "aws_iam_role" "query" {
  name = "${var.project_name}-query-role-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Component = "compute"
  }
}

resource "aws_iam_role_policy" "query" {
  name = "${var.project_name}-query-policy-${var.environment}"
  role = aws_iam_role.query.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "CloudWatchLogs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:*:*"
      },
      {
        Sid    = "S3WikiRead"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:ListBucket"
        ]
        Resource = [
          var.wiki_bucket_arn,
          "${var.wiki_bucket_arn}/*"
        ]
      },
      {
        Sid    = "DynamoDBReadWrite"
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:DeleteItem",
          "dynamodb:Query",
          "dynamodb:Scan"
        ]
        Resource = [
          var.metadata_table_arn,
          "${var.metadata_table_arn}/index/*"
        ]
      },
      {
        Sid    = "BedrockInvoke"
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel"
        ]
        Resource = "*"
      }
    ]
  })
}

# =============================================================================
# IAM — Lint Lambda Execution Role
# Permissions: S3 read (Wiki), DynamoDB read/write, Bedrock Invoke
# =============================================================================
resource "aws_iam_role" "lint" {
  name = "${var.project_name}-lint-role-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Component = "compute"
  }
}

resource "aws_iam_role_policy" "lint" {
  name = "${var.project_name}-lint-policy-${var.environment}"
  role = aws_iam_role.lint.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "CloudWatchLogs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:*:*"
      },
      {
        Sid    = "S3WikiRead"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:ListBucket"
        ]
        Resource = [
          var.wiki_bucket_arn,
          "${var.wiki_bucket_arn}/*"
        ]
      },
      {
        Sid    = "DynamoDBReadWrite"
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:DeleteItem",
          "dynamodb:Query",
          "dynamodb:Scan"
        ]
        Resource = [
          var.metadata_table_arn,
          "${var.metadata_table_arn}/index/*"
        ]
      },
      {
        Sid    = "BedrockInvoke"
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel"
        ]
        Resource = "*"
      }
    ]
  })
}

# =============================================================================
# Lambda Functions
# =============================================================================

# -----------------------------------------------------------------------------
# Ingest Lambda — processes uploads and generates wiki pages
# 15-minute timeout for large document ingestion
# -----------------------------------------------------------------------------
resource "aws_lambda_function" "ingest" {
  function_name = "${var.project_name}-ingest-${var.environment}"
  role          = aws_iam_role.ingest.arn
  handler       = "handler.lambda_handler"
  runtime       = "python3.12"
  timeout       = 900
  memory_size   = 256

  filename         = data.archive_file.ingest.output_path
  source_code_hash = data.archive_file.ingest.output_base64sha256

  environment {
    variables = local.lambda_env_vars
  }

  tags = {
    Component = "compute"
  }
}

# -----------------------------------------------------------------------------
# Query Lambda — wiki browsing, search, natural language queries, logs
# 5-minute timeout
# -----------------------------------------------------------------------------
resource "aws_lambda_function" "query" {
  function_name = "${var.project_name}-query-${var.environment}"
  role          = aws_iam_role.query.arn
  handler       = "handler.lambda_handler"
  runtime       = "python3.12"
  timeout       = 300
  memory_size   = 256

  filename         = data.archive_file.query.output_path
  source_code_hash = data.archive_file.query.output_base64sha256

  environment {
    variables = local.lambda_env_vars
  }

  tags = {
    Component = "compute"
  }
}

# -----------------------------------------------------------------------------
# Lint Lambda — wiki health checks and consistency validation
# 5-minute timeout
# -----------------------------------------------------------------------------
resource "aws_lambda_function" "lint" {
  function_name = "${var.project_name}-lint-${var.environment}"
  role          = aws_iam_role.lint.arn
  handler       = "handler.lambda_handler"
  runtime       = "python3.12"
  timeout       = 300
  memory_size   = 256

  filename         = data.archive_file.lint.output_path
  source_code_hash = data.archive_file.lint.output_base64sha256

  environment {
    variables = local.lambda_env_vars
  }

  tags = {
    Component = "compute"
  }
}
