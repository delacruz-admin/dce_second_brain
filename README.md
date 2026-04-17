# Second Brain

An AWS-native personal knowledge management platform based on the LLM Wiki pattern. Upload raw source material (articles, papers, notes, transcripts) and let Amazon Bedrock compile them into a structured, cross-referenced wiki with summaries, entity pages, concept pages, and synthesis documents.

## Architecture

- **Frontend:** React + Vite + Tailwind CSS SPA served via CloudFront
- **API:** Amazon API Gateway (REST) with Cognito JWT Authorizer
- **Compute:** AWS Lambda (Python 3.12) — Ingest, Query, and Lint services
- **AI:** Amazon Bedrock (Nova Lite v1) for content generation
- **Storage:** S3 (raw files + wiki pages) and DynamoDB (metadata + logs)
- **Auth:** Amazon Cognito User Pools with Hosted UI

## Project Structure

```
second-brain/
├── frontend/              # React + Vite + Tailwind SPA
├── functions/             # Lambda function handlers
│   ├── shared/            # Shared Wiki Engine library
│   ├── ingest/            # Ingest Service (upload, process, synthesize)
│   ├── query/             # Query Service (browse, search, ask, logs)
│   └── lint/              # Lint Service (health checks)
├── infra/                 # Terraform infrastructure-as-code
│   └── modules/           # Reusable Terraform modules
│       ├── auth/          # Cognito User Pool, Client, Authorizer
│       ├── storage/       # S3 buckets, DynamoDB table
│       ├── compute/       # Lambda functions + IAM roles
│       ├── api/           # API Gateway REST API
│       └── cdn/           # CloudFront distribution
├── .gitignore
└── README.md
```

## Local Development Setup

### Prerequisites

- [Node.js](https://nodejs.org/) v18+ and npm
- [Python](https://www.python.org/) 3.12+
- [Terraform](https://www.terraform.io/) v1.5+
- [AWS CLI](https://aws.amazon.com/cli/) v2, configured with credentials

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The dev server starts at `http://localhost:5173`.

### Backend (Lambda functions)

```bash
cd functions
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Run tests:

```bash
pytest
```

### Infrastructure

Preview changes (do not apply without review):

```bash
cd infra
terraform init
terraform plan -var-file=dev.tfvars
```

## Core Workflows

1. **Ingest** — Upload a document, trigger processing. The Wiki Engine extracts entities, concepts, and summaries into interlinked markdown pages.
2. **Query** — Ask natural language questions. The Query Service searches the wiki and synthesizes answers with citations.
3. **Lint** — Run health checks to find orphan pages, broken links, contradictions, and stale content.

## Configuration

Key settings are managed via Terraform variables and Lambda environment variables:

| Variable | Default | Description |
|---|---|---|
| `model_id` | `amazon.nova-lite-v1:0` | Bedrock model for content generation |
| `max_file_size_mb` | `10` | Maximum upload file size in MB |
| `stale_threshold_days` | `90` | Days before a page is flagged as stale |
