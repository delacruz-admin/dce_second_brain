# -----------------------------------------------------------------------------
# Storage Module
# Defines S3 buckets for Raw Store, Wiki Store, and Frontend hosting.
# -----------------------------------------------------------------------------

# -----------------------------------------------------------------------------
# Raw Store — immutable source documents, versioned
# -----------------------------------------------------------------------------
resource "aws_s3_bucket" "raw" {
  bucket = "${var.project_name}-raw-${var.environment}"

  tags = {
    Component = "storage"
  }
}

resource "aws_s3_bucket_versioning" "raw" {
  bucket = aws_s3_bucket.raw.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "raw" {
  bucket = aws_s3_bucket.raw.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# -----------------------------------------------------------------------------
# Wiki Store — LLM-generated wiki pages, versioned
# -----------------------------------------------------------------------------
resource "aws_s3_bucket" "wiki" {
  bucket = "${var.project_name}-wiki-${var.environment}"

  tags = {
    Component = "storage"
  }
}

resource "aws_s3_bucket_versioning" "wiki" {
  bucket = aws_s3_bucket.wiki.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "wiki" {
  bucket = aws_s3_bucket.wiki.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# -----------------------------------------------------------------------------
# Frontend Hosting — static assets served via CloudFront OAC
# -----------------------------------------------------------------------------
resource "aws_s3_bucket" "frontend" {
  bucket = "${var.project_name}-frontend-${var.environment}"

  tags = {
    Component = "frontend"
  }
}

resource "aws_s3_bucket_public_access_block" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# -----------------------------------------------------------------------------
# Metadata Store — DynamoDB single-table design for all metadata
# Composite primary key (PK, SK) with GSI1 for title-based search
# -----------------------------------------------------------------------------
resource "aws_dynamodb_table" "metadata" {
  name         = "${var.project_name}-metadata-${var.environment}"
  billing_mode = "PAY_PER_REQUEST"

  hash_key  = "PK"
  range_key = "SK"

  attribute {
    name = "PK"
    type = "S"
  }

  attribute {
    name = "SK"
    type = "S"
  }

  attribute {
    name = "GSI1SK"
    type = "S"
  }

  global_secondary_index {
    name            = "GSI1"
    hash_key        = "PK"
    range_key       = "GSI1SK"
    projection_type = "ALL"
  }

  tags = {
    Component = "storage"
  }
}
