# Project Standards & Architecture Guidelines

These rules apply to every new project. Follow them by default unless the user explicitly overrides a specific choice.

---

## Frontend

- **Framework:** React (Vite as the build tool)
- **Styling:** Tailwind CSS — no other CSS frameworks
- **Component pattern:** Functional components with hooks only, no class components
- **State management:** React Context for simple state, Zustand for anything more complex
- **No static HTML prototypes** — always scaffold a proper React app

---

## Backend

- **IaC tool:** Terraform (HashiCorp) for all infrastructure-as-code
- **API layer:** Amazon API Gateway (REST API) backed by AWS Lambda functions
- **Language:** Python 3.12 for Lambda handlers unless the user specifies otherwise
- **Each Lambda should do one thing** — keep handlers small and focused
- **Terraform layout:** Use a `infra/` directory at the project root with `main.tf`, `variables.tf`, `outputs.tf`, and environment-specific `*.tfvars` files
- **Local dev:** Use `terraform plan` to preview changes; for Lambda testing use a local invocation tool or integration tests
- **State management:** Use an S3 backend with DynamoDB state locking — define in `backend.tf`
- **API authentication:** Always add a Cognito Authorizer to the API Gateway from the start — never deploy unauthenticated endpoints
  - Attach a `aws_api_gateway_authorizer` resource of type `COGNITO_USER_POOLS` to the REST API
  - Ensure CORS preflight (OPTIONS) methods do not require authorization

---

## Generative AI

- **Platform:** Amazon Bedrock — never call third-party LLM APIs (OpenAI, Anthropic direct, etc.) from application code
- **Default model:** `amazon.nova-lite-v1:0` as the starting point for all GenAI features
- **Model IDs are config, not hardcode** — store the model ID in an environment variable or SSM Parameter Store so it can be swapped without a code change
- **Agents:** Use **Amazon Bedrock Agent Core** for anything requiring agentic behavior (multi-step reasoning, tool use, memory, orchestration)
- **Embeddings / RAG:** Use Bedrock Knowledge Bases when retrieval-augmented generation is needed

---

## Database

- **Default (NoSQL):** Amazon DynamoDB — prefer this for most use cases; serverless, no cluster to manage
  - Use single-table design where practical
  - Define GSIs in the Terraform config
- **Relational (when truly needed):** Amazon RDS Aurora Serverless v2 with PostgreSQL
  - Only reach for this when the data model genuinely requires relational integrity or complex joins
  - Use Aurora Serverless v2 so it scales to zero

---

## Storage

- **Object/file storage:** Amazon S3
  - Separate buckets per concern (uploads, processed output, static assets, etc.)
  - Enable versioning on buckets that hold user data
  - Never store secrets or credentials in S3

---

## Authentication

- **Auth platform:** Amazon Cognito
  - User Pools for authentication (sign-up, sign-in, MFA)
  - Identity Pools if AWS resource access from the client is needed
  - Protect API Gateway endpoints with a Cognito Authorizer — not API keys
  - JWT tokens only; never roll custom auth
- **Always include in the Terraform config from day one:**
  - `aws_cognito_user_pool` with email-based sign-up and password policy
  - `aws_cognito_user_pool_client` with implicit OAuth flow (no secret), scopes: openid, email, profile
  - `aws_cognito_user_pool_domain` for the hosted sign-in UI
  - Callback/logout URLs for both `http://localhost:*` (dev) and the CloudFront distribution URL (prod)
- **Frontend auth pattern:** Use Cognito Hosted UI with implicit flow — no Amplify SDK needed
  - Store the ID token in `sessionStorage` (not `localStorage`)
  - Attach the token as the `Authorization` header on every API request
  - Redirect to Cognito sign-in if the token is missing or expired

---

## Resource Tagging

Every AWS resource that supports tags must be tagged. Tags are the primary mechanism for cost allocation, ownership tracking, security auditing, and lifecycle management across a shared account with multiple products.

### Required Tags (mandatory on every resource)

| Tag Key | Description | Example Values |
|---|---|---|
| `Project` | Product/application identifier — matches the Terraform `project_name` variable | `ocg-portal`, `arb-intake`, `matter-analytics` |
| `Environment` | Deployment stage | `dev`, `uat`, `staging`, `prod` |
| `Owner` | Team or individual responsible for the resource | `technology-infrastructure`, `data-science` |
| `CostCenter` | Finance cost-center code for billing attribution | `CC-12345` |
| `ManagedBy` | How the resource is provisioned — prevents click-ops drift | `terraform` |

### Recommended Tags (add when applicable)

| Tag Key | Description | Example Values |
|---|---|---|
| `Component` | Logical component within the product | `api`, `frontend`, `auth`, `data` |
| `DataClassification` | Sensitivity level of data the resource handles | `public`, `internal`, `confidential`, `restricted` |
| `Compliance` | Regulatory frameworks that apply | `soc2`, `gdpr`, `pci`, `none` |

### Terraform Implementation

- Use `default_tags` on the AWS provider to apply the required tags automatically to every resource — no per-resource boilerplate needed
- Define tag values as Terraform variables so they can differ per environment via `*.tfvars` files
- Per-resource `tags` blocks should only add resource-specific tags (like `Component`) on top of the defaults
- The `default_tags` block must include at minimum: `Project`, `Environment`, `Owner`, `CostCenter`, `ManagedBy`

```hcl
provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = var.environment
      Owner       = var.owner
      CostCenter  = var.cost_center
      ManagedBy   = "terraform"
    }
  }
}
```

- Never hard-code tag values in resource blocks — always reference variables
- If a resource needs an additional tag (e.g., `Component = "api"`), add it in the resource's `tags` block — it merges with `default_tags`
- Run `aws resourcegroupstaggingapi get-resources --tag-filters Key=Project,Values=<name>` to audit tag coverage

### Naming Convention for Tag Values

- All lowercase, hyphen-separated: `ocg-portal`, `technology-infrastructure`
- No spaces, no underscores, no camelCase
- Environment values are a fixed enum: `dev`, `uat`, `staging`, `prod`

---

## General Principles

- **Serverless first** — avoid EC2, ECS, or any always-on compute unless there is a clear reason
- **Infrastructure as code always** — every AWS resource must be defined in Terraform, never click-ops
- **Environment variables for config** — no hardcoded ARNs, URLs, table names, or model IDs in code
- **Least privilege IAM** — Lambda execution roles get only the permissions they need, nothing more
- **Secrets:** Use AWS Secrets Manager or SSM Parameter Store — never `.env` files committed to source control

---

## Frontend Hosting

- **Always include S3 + CloudFront in the Terraform config** — never rely solely on `localhost` or manual S3 static hosting
  - S3 bucket with all public access blocked (no static website hosting mode)
  - CloudFront Origin Access Control (OAC) — only CloudFront can read from the bucket
  - CloudFront distribution with HTTPS redirect, gzip compression, and `CachingOptimized` cache policy
  - SPA routing: add `CustomErrorResponses` for 403 and 404 → `/index.html` with 200 status
- **Deploy flow:** `npm run build` → `aws s3 sync dist/ s3://BUCKET --delete` → `aws cloudfront create-invalidation`
- **Output the CloudFront URL, bucket name, and distribution ID** via Terraform outputs for easy scripting

---

## Project Scaffold Checklist

When spinning up a new project, always create:

```
project-root/
├── frontend/          # React + Vite + Tailwind
│   ├── src/
│   │   ├── auth.js    # Cognito hosted UI auth helper
│   │   └── api/
│   │       └── client.js  # API client with Authorization header
│   ├── index.html
│   ├── vite.config.js
│   └── tailwind.config.js
├── infra/             # Terraform project
│   ├── main.tf        # Must include: API Gateway + Cognito Authorizer,
│   │                  #   Cognito User Pool + Client + Domain,
│   │                  #   S3 bucket + CloudFront distribution,
│   │                  #   DynamoDB tables, Lambda functions
│   ├── variables.tf   # Input variables
│   ├── outputs.tf     # Stack outputs
│   ├── backend.tf     # S3 + DynamoDB state backend
│   └── modules/       # Reusable Terraform modules
├── functions/         # one folder per Lambda handler
├── .gitignore
└── README.md          # includes local dev setup instructions
```

---

## Quick Reference — AWS Service Decisions

| Need | Use |
|---|---|
| REST API | API Gateway + Lambda (Terraform) |
| API authentication | Cognito Authorizer on API Gateway (include from day one) |
| GenAI / LLM calls | Bedrock — `amazon.nova-lite-v1:0` default |
| Agentic AI workflows | Bedrock Agent Core |
| NoSQL data | DynamoDB |
| Relational data | Aurora Serverless v2 (PostgreSQL) |
| File / object storage | S3 |
| Frontend hosting | S3 + CloudFront (OAC, HTTPS, SPA fallback) |
| Auth | Cognito User Pools + Hosted UI |
| Secrets | Secrets Manager / SSM Parameter Store |
| Frontend | React + Vite + Tailwind |
