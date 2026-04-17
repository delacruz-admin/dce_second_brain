# Design Document: Second Brain

## Overview

Second Brain is an AWS-native personal knowledge management platform that transforms raw source material into a structured, cross-referenced wiki using Amazon Bedrock LLMs. The system follows a serverless architecture with three core services (Ingest, Query, Lint), a React SPA frontend, and multi-tenant data isolation via Cognito user IDs.

The platform implements the LLM Wiki pattern: users upload documents, the Wiki Engine processes them through Bedrock to extract entities, concepts, and summaries, then organizes everything into interlinked markdown pages with YAML frontmatter. Users browse the wiki, ask natural language questions, and run health checks — all through a web interface.

### Key Design Decisions

1. **Single DynamoDB table design** — All metadata (page records, index entries, log entries, upload records) share one table with composite keys, reducing operational overhead and enabling transactional writes across record types.
2. **S3 for wiki content, DynamoDB for metadata** — Markdown pages live in S3 (cheap, versioned, unlimited size), while structured metadata lives in DynamoDB (fast queries, GSI support). This avoids storing large text blobs in DynamoDB.
3. **Synchronous ingestion** — Ingest runs synchronously within a single Lambda invocation (up to 15 min timeout). For the MVP, this keeps the architecture simple. Async (SQS/Step Functions) can be added later if ingestion times exceed limits.
4. **Frontend parsers for frontmatter and wikilinks** — Parsing and serialization of YAML frontmatter and `[[wikilink]]` syntax happens in the frontend (JavaScript/TypeScript). This enables instant rendering without round-trips and makes the parsers independently testable with property-based tests.
5. **Cognito user ID as partition key** — Every data access path is scoped by the authenticated user's `sub` claim, providing tenant isolation at the data model level without IAM policy complexity.

## Architecture

### System Architecture Diagram

```mermaid
graph TB
    subgraph "Frontend (S3 + CloudFront)"
        FE[React SPA<br/>Vite + Tailwind]
    end

    subgraph "Auth"
        CUP[Cognito User Pool]
        CHU[Cognito Hosted UI]
    end

    subgraph "API Layer"
        APIGW[API Gateway<br/>REST API]
        AUTH[Cognito Authorizer]
    end

    subgraph "Compute (Lambda)"
        INGEST[Ingest Service<br/>Python 3.12]
        QUERY[Query Service<br/>Python 3.12]
        LINT[Lint Service<br/>Python 3.12]
    end

    subgraph "AI"
        BEDROCK[Amazon Bedrock<br/>Nova Lite v1]
    end

    subgraph "Storage"
        RAW[Raw Store<br/>S3 Bucket]
        WIKI[Wiki Store<br/>S3 Bucket]
        DDB[Metadata Store<br/>DynamoDB]
    end

    FE -->|Auth redirect| CHU
    CHU -->|JWT token| FE
    FE -->|API calls + JWT| APIGW
    APIGW -->|Validate JWT| AUTH
    AUTH -->|Verify| CUP
    APIGW --> INGEST
    APIGW --> QUERY
    APIGW --> LINT
    INGEST --> RAW
    INGEST --> WIKI
    INGEST --> DDB
    INGEST --> BEDROCK
    QUERY --> WIKI
    QUERY --> DDB
    QUERY --> BEDROCK
    LINT --> WIKI
    LINT --> DDB
    LINT --> BEDROCK
```

### Request Flow

1. User opens the app → CloudFront serves the React SPA from S3.
2. SPA checks `sessionStorage` for a valid JWT. If missing/expired → redirect to Cognito Hosted UI.
3. After sign-in, Cognito redirects back with an ID token. SPA stores it in `sessionStorage`.
4. All API calls include the JWT as `Authorization: Bearer <token>`.
5. API Gateway validates the JWT via the Cognito Authorizer, extracts the `sub` claim, and passes it to Lambda via `event.requestContext.authorizer.claims.sub`.
6. Each Lambda scopes all S3 and DynamoDB operations to the user's `sub` prefix/partition key.

## Components and Interfaces

### API Endpoints

All endpoints require a valid Cognito JWT in the `Authorization` header (except OPTIONS preflight).

| Method | Path | Lambda | Description |
|--------|------|--------|-------------|
| POST | `/sources/upload` | Ingest | Upload a raw source file (multipart/form-data) |
| POST | `/sources/{sourceId}/ingest` | Ingest | Trigger wiki generation for an uploaded source |
| GET | `/wiki/index` | Query | Retrieve the master index page |
| GET | `/wiki/pages/{type}/{slug}` | Query | Retrieve a specific wiki page |
| GET | `/wiki/search?q={query}` | Query | Search wiki pages by title/type |
| POST | `/wiki/query` | Query | Ask a natural language question |
| POST | `/wiki/synthesis` | Ingest | Save a query answer as a Synthesis_Page |
| POST | `/wiki/lint` | Lint | Trigger a lint health check |
| GET | `/logs` | Query | Retrieve operation log entries (paginated) |

### Lambda Functions

#### Ingest Service (`functions/ingest/`)

Handles file upload, wiki generation, and synthesis page creation.

```python
# Handler: functions/ingest/handler.py

def upload_handler(event, context):
    """POST /sources/upload
    - Validates file format (.txt, .md, .pdf, .html) and size (≤10 MB)
    - Stores file in Raw_Store: {user_id}/raw/{uuid}_{filename}
    - Records upload metadata in Metadata_Store
    - Returns: { sourceId, filename, uploadedAt }
    """

def ingest_handler(event, context):
    """POST /sources/{sourceId}/ingest
    - Reads raw file from Raw_Store
    - Extracts text content (plain read for .txt/.md, parsing for .pdf/.html)
    - Invokes Wiki_Engine to generate/update wiki pages
    - Returns: { pagesCreated: [...], pagesUpdated: [...] }
    """

def save_synthesis_handler(event, context):
    """POST /wiki/synthesis
    - Receives answer text and source citations
    - Invokes Wiki_Engine to create a Synthesis_Page
    - Returns: { pageSlug, pageType }
    """
```

#### Query Service (`functions/query/`)

Handles wiki browsing, search, natural language queries, and log retrieval.

```python
# Handler: functions/query/handler.py

def get_index_handler(event, context):
    """GET /wiki/index
    - Queries Metadata_Store for all page records for the user
    - Groups by type (sources, entities, concepts, synthesis)
    - Returns: { sources: [...], entities: [...], concepts: [...], synthesis: [...] }
    """

def get_page_handler(event, context):
    """GET /wiki/pages/{type}/{slug}
    - Reads markdown file from Wiki_Store: {user_id}/wiki/{type}/{slug}.md
    - Returns: { content (raw markdown), metadata (from DynamoDB) }
    """

def search_handler(event, context):
    """GET /wiki/search?q={query}
    - Queries Metadata_Store GSI to filter pages by title prefix and type
    - Returns: { results: [{ slug, title, type, confidence, updatedAt }] }
    """

def query_handler(event, context):
    """POST /wiki/query
    - Searches Metadata_Store for relevant pages based on question keywords
    - Reads top-N page contents from Wiki_Store
    - Invokes Bedrock with the question + retrieved context
    - Returns: { answer, citations: [{ slug, title, type }] }
    """

def get_logs_handler(event, context):
    """GET /logs?limit={n}&nextToken={token}&type={opType}
    - Queries Metadata_Store for log entries, reverse chronological
    - Supports pagination via lastEvaluatedKey
    - Returns: { entries: [...], nextToken }
    """
```

#### Lint Service (`functions/lint/`)

Runs wiki health checks.

```python
# Handler: functions/lint/handler.py

def lint_handler(event, context):
    """POST /wiki/lint
    - Lists all wiki pages for the user from Metadata_Store
    - Builds a link graph from wikilinks in each page
    - Detects orphan pages (no incoming links)
    - Detects broken links (references to non-existent pages)
    - Checks for stale pages (updated > 90 days ago)
    - Invokes Bedrock to check for contradictions between related pages
    - Appends a Log_Entry with the lint summary
    - Returns: { orphans: [...], brokenLinks: [...], contradictions: [...], stale: [...] }
    """
```

### Wiki Engine (Shared Library: `functions/shared/wiki_engine.py`)

The Wiki Engine is a Python module shared across Lambda functions. It encapsulates all Bedrock interactions and wiki page management logic.

```python
class WikiEngine:
    def __init__(self, user_id: str, bedrock_client, s3_client, ddb_resource):
        """Initialize with authenticated user context and AWS clients."""

    def generate_source_page(self, raw_content: str, raw_s3_key: str) -> SourceResult:
        """Process raw content through Bedrock, produce a Source_Page.
        Returns the source page and lists of entities/concepts identified."""

    def create_or_update_entity_page(self, entity_name: str, context: str, source_slug: str) -> str:
        """Create a new Entity_Page or merge new info into an existing one."""

    def create_or_update_concept_page(self, concept_name: str, context: str, source_slug: str) -> str:
        """Create a new Concept_Page or merge new info into an existing one."""

    def create_synthesis_page(self, title: str, content: str, citations: list[str]) -> str:
        """Create a Synthesis_Page from a query answer."""

    def update_index(self, pages_changed: list[str]) -> None:
        """Update the Index_Page in DynamoDB with new/modified page entries."""

    def append_log(self, operation: str, summary: dict) -> None:
        """Append a Log_Entry to the Metadata_Store."""

    def _invoke_bedrock(self, prompt: str, system_prompt: str) -> str:
        """Call Bedrock InvokeModel with the configured model ID."""

    def _build_frontmatter(self, title: str, page_type: str, sources: list, related: list, confidence: str) -> dict:
        """Construct a frontmatter dict with all required fields."""

    def _to_kebab_case(self, name: str) -> str:
        """Convert a page title to a kebab-case filename slug."""

    def _write_wiki_page(self, page_type: str, slug: str, frontmatter: dict, body: str) -> None:
        """Serialize frontmatter + body to markdown and write to Wiki_Store + Metadata_Store."""
```

### Frontend Components

```
frontend/src/
├── auth.js                    # Cognito Hosted UI helpers (login, logout, getToken, isAuthenticated)
├── api/
│   └── client.js              # Axios/fetch wrapper that attaches Authorization header
├── parsers/
│   ├── frontmatter.ts         # parseFrontmatter(), serializeFrontmatter()
│   └── wikilinks.ts           # parseWikilinks(), serializeWikilinks()
├── components/
│   ├── Layout.jsx             # App shell with nav sidebar
│   ├── ProtectedRoute.jsx     # Redirects to Cognito if not authenticated
│   ├── wiki/
│   │   ├── IndexPage.jsx      # Categorized list of all wiki pages
│   │   ├── WikiPage.jsx       # Single page viewer with metadata panel
│   │   ├── MetadataPanel.jsx  # Frontmatter fields display
│   │   ├── WikilinkRenderer.jsx  # Renders [[links]] as clickable <a> tags
│   │   └── SearchBar.jsx      # Filters index by title/type
│   ├── ingest/
│   │   ├── UploadForm.jsx     # File upload with drag-and-drop
│   │   └── IngestStatus.jsx   # Progress/result display for ingestion
│   ├── query/
│   │   ├── QueryInput.jsx     # Natural language question input
│   │   ├── QueryResult.jsx    # Answer display with citations
│   │   └── SaveSynthesis.jsx  # Button to save answer as Synthesis_Page
│   ├── lint/
│   │   ├── LintTrigger.jsx    # Button to start lint
│   │   └── LintReport.jsx     # Categorized issue display
│   └── logs/
│       └── ActivityLog.jsx    # Paginated log entries
├── pages/
│   ├── DashboardPage.jsx      # Landing page after login
│   ├── WikiBrowserPage.jsx    # Wiki index + page viewer
│   ├── UploadPage.jsx         # Source upload + ingest trigger
│   ├── QueryPage.jsx          # Query interface
│   ├── LintPage.jsx           # Lint trigger + report
│   └── LogsPage.jsx           # Activity log viewer
├── App.jsx                    # Router setup with ProtectedRoute
└── main.jsx                   # Vite entry point
```

### Frontmatter Parser (`frontend/src/parsers/frontmatter.ts`)

```typescript
interface WikiFrontmatter {
  title: string;
  type: 'source' | 'entity' | 'concept' | 'synthesis';
  sources: string[];
  related: string[];
  created: string;   // ISO 8601
  updated: string;   // ISO 8601
  confidence: 'low' | 'medium' | 'high';
}

interface ParsedWikiPage {
  frontmatter: WikiFrontmatter;
  body: string;
}

/**
 * Parse a markdown string with YAML frontmatter delimited by '---'.
 * Returns the structured frontmatter and the remaining body content.
 */
function parseFrontmatter(markdown: string): ParsedWikiPage;

/**
 * Serialize a WikiFrontmatter object back into a YAML frontmatter block
 * with '---' delimiters, followed by the body content.
 */
function serializeFrontmatter(page: ParsedWikiPage): string;
```

### Wikilink Parser (`frontend/src/parsers/wikilinks.ts`)

```typescript
interface WikilinkMatch {
  fullMatch: string;    // "[[page-name]]"
  pageName: string;     // "page-name"
  startIndex: number;
  endIndex: number;
}

/**
 * Extract all valid wikilinks from markdown content.
 * Valid wikilinks match the pattern [[non-empty-page-name]].
 * Ignores: single brackets, empty brackets [[]], nested brackets.
 */
function parseWikilinks(content: string): WikilinkMatch[];

/**
 * Replace page name references with [[page-name]] notation.
 */
function serializeWikilinks(content: string, links: WikilinkMatch[]): string;

/**
 * Render markdown content with wikilinks replaced by React elements.
 * Non-wikilink bracket patterns are left unmodified.
 */
function renderWikilinks(content: string): (string | ReactElement)[];
```


## Data Models

### DynamoDB Single-Table Design (Metadata_Store)

All records share one DynamoDB table with a composite primary key (`PK`, `SK`) and a Global Secondary Index for search and time-based queries.

**Table Name:** `second-brain-metadata-{environment}`

| Access Pattern | PK | SK | Description |
|---|---|---|---|
| Get page metadata | `USER#{userId}` | `PAGE#{type}#{slug}` | Wiki page metadata record |
| List pages by type | `USER#{userId}` | `PAGE#{type}#` (begins_with) | All pages of a given type |
| List all pages | `USER#{userId}` | `PAGE#` (begins_with) | All wiki pages for the user |
| Get upload record | `USER#{userId}` | `UPLOAD#{sourceId}` | Raw file upload metadata |
| List uploads | `USER#{userId}` | `UPLOAD#` (begins_with) | All uploads for the user |
| Get log entry | `USER#{userId}` | `LOG#{timestamp}#{uuid}` | Single operation log entry |
| List logs (recent first) | `USER#{userId}` | `LOG#` (begins_with, ScanIndexForward=false) | Reverse-chronological logs |
| Search pages by title | GSI1: `PK` / `GSI1SK` | `GSI1SK = TITLE#{lowercase-title}` | Title prefix search |

**GSI1 (Global Secondary Index):**
- Partition Key: `PK` (same as table)
- Sort Key: `GSI1SK`
- Projection: `ALL`

### Page Metadata Record

```json
{
  "PK": "USER#abc-123",
  "SK": "PAGE#entity#andrej-karpathy",
  "GSI1SK": "TITLE#andrej-karpathy",
  "title": "Andrej Karpathy",
  "pageType": "entity",
  "slug": "andrej-karpathy",
  "s3Key": "abc-123/wiki/entities/andrej-karpathy.md",
  "sources": ["abc-123/raw/uuid1_paper.pdf"],
  "related": ["neural-networks", "tesla-autopilot", "openai"],
  "confidence": "high",
  "createdAt": "2025-01-15T10:30:00Z",
  "updatedAt": "2025-01-20T14:00:00Z"
}
```

### Upload Record

```json
{
  "PK": "USER#abc-123",
  "SK": "UPLOAD#src-uuid-456",
  "sourceId": "src-uuid-456",
  "filename": "karpathy-lecture-notes.md",
  "contentType": "text/markdown",
  "fileSize": 45230,
  "s3Key": "abc-123/raw/src-uuid-456_karpathy-lecture-notes.md",
  "uploadedAt": "2025-01-15T10:00:00Z",
  "ingested": true,
  "ingestedAt": "2025-01-15T10:05:00Z"
}
```

### Log Entry Record

```json
{
  "PK": "USER#abc-123",
  "SK": "LOG#2025-01-15T10:05:00Z#uuid-789",
  "operationType": "ingest",
  "timestamp": "2025-01-15T10:05:00Z",
  "userId": "abc-123",
  "summary": {
    "sourceFile": "karpathy-lecture-notes.md",
    "pagesCreated": ["sources/karpathy-lecture-notes", "entities/andrej-karpathy"],
    "pagesUpdated": ["concepts/neural-networks"]
  }
}
```

### S3 Key Structure

#### Raw Store (`second-brain-raw-{environment}`)

```
{userId}/raw/{sourceId}_{original-filename}
```

Example: `abc-123/raw/src-uuid-456_karpathy-lecture-notes.md`

- Versioning enabled (immutable source preservation)
- Objects are never deleted or overwritten

#### Wiki Store (`second-brain-wiki-{environment}`)

```
{userId}/wiki/{type}/{slug}.md
```

Examples:
- `abc-123/wiki/sources/karpathy-lecture-notes.md`
- `abc-123/wiki/entities/andrej-karpathy.md`
- `abc-123/wiki/concepts/neural-networks.md`
- `abc-123/wiki/synthesis/transformer-architecture-comparison.md`
- `abc-123/wiki/index.md`

#### Frontend Hosting (`second-brain-frontend-{environment}`)

```
index.html
assets/
  *.js
  *.css
```

- All public access blocked; served exclusively through CloudFront OAC
- SPA fallback: 403/404 → `/index.html` with 200 status

### Wiki Page Markdown Structure

Every wiki page follows this structure:

```markdown
---
title: "Andrej Karpathy"
type: entity
sources:
  - "abc-123/raw/src-uuid-456_karpathy-lecture-notes.md"
related:
  - "[[neural-networks]]"
  - "[[tesla-autopilot]]"
  - "[[openai]]"
created: "2025-01-15T10:30:00Z"
updated: "2025-01-20T14:00:00Z"
confidence: high
---

# Andrej Karpathy

Andrej Karpathy is a computer scientist and AI researcher known for...

## Key Contributions

- Director of AI at [[tesla-autopilot|Tesla]]
- Co-founder of [[openai|OpenAI]]
- Pioneered work in [[neural-networks]] for computer vision

## Related Concepts

- [[deep-learning]]
- [[transformer-architecture]]
```

### Terraform Module Structure

```
infra/
├── main.tf              # Root module, composes all child modules
├── variables.tf         # Input variables (project_name, environment, model_id, etc.)
├── outputs.tf           # Stack outputs (CloudFront URL, API URL, bucket names)
├── backend.tf           # S3 + DynamoDB state backend
├── dev.tfvars           # Dev environment values
├── prod.tfvars          # Prod environment values
└── modules/
    ├── auth/            # Cognito User Pool, Client, Domain, Authorizer
    │   ├── main.tf
    │   ├── variables.tf
    │   └── outputs.tf
    ├── api/             # API Gateway REST API, resources, methods, deployments
    │   ├── main.tf
    │   ├── variables.tf
    │   └── outputs.tf
    ├── storage/         # S3 buckets (Raw, Wiki, Frontend), DynamoDB table + GSI
    │   ├── main.tf
    │   ├── variables.tf
    │   └── outputs.tf
    ├── compute/         # Lambda functions (Ingest, Query, Lint) + IAM roles
    │   ├── main.tf
    │   ├── variables.tf
    │   └── outputs.tf
    └── cdn/             # CloudFront distribution + OAC
        ├── main.tf
        ├── variables.tf
        └── outputs.tf
```

### Authentication Flow

```mermaid
sequenceDiagram
    participant User
    participant SPA as Frontend SPA
    participant SS as sessionStorage
    participant CHU as Cognito Hosted UI
    participant APIGW as API Gateway
    participant AUTH as Cognito Authorizer
    participant Lambda

    User->>SPA: Open app
    SPA->>SS: Check for ID token
    alt No valid token
        SPA->>CHU: Redirect to sign-in
        User->>CHU: Enter credentials
        CHU->>SPA: Redirect with ID token in URL fragment
        SPA->>SS: Store ID token
    end
    SPA->>APIGW: API request + Authorization: Bearer {token}
    APIGW->>AUTH: Validate JWT
    AUTH->>APIGW: Claims (sub, email, etc.)
    APIGW->>Lambda: Invoke with claims in requestContext
    Lambda->>Lambda: Extract userId from claims.sub
    Lambda-->>APIGW: Response
    APIGW-->>SPA: Response
    SPA-->>User: Render result
```

### Multi-Tenant Isolation

Tenant isolation is enforced at three levels:

1. **API Gateway layer** — The Cognito Authorizer validates the JWT and extracts the `sub` claim. Only authenticated requests reach Lambda.
2. **Lambda layer** — Every handler extracts `user_id = event['requestContext']['authorizer']['claims']['sub']` and uses it to prefix all S3 keys and as the DynamoDB partition key. There is no code path that accesses data without the user scope.
3. **Data layer** — DynamoDB partition key is `USER#{userId}`, S3 keys are prefixed with `{userId}/`. Even if a Lambda bug occurred, the key structure prevents cross-tenant data access within normal query patterns.

IAM roles grant Lambda functions access to the full S3 bucket and DynamoDB table (not per-user). Isolation is enforced in application code via key prefixing, not IAM conditions. This is simpler to manage and sufficient for a single-product multi-tenant SaaS where all users share the same Lambda functions.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Upload validation accepts only valid files

*For any* file with a filename and size, the upload validation function should accept the file if and only if the file extension is in the set {`.txt`, `.md`, `.pdf`, `.html`} AND the file size is ≤ 10 MB. All other files should be rejected with an appropriate error.

**Validates: Requirements 2.4, 2.5, 2.6**

### Property 2: Frontmatter builder produces all required fields

*For any* valid combination of title (non-empty string), type (one of source, entity, concept, synthesis), sources (list of strings), related (list of strings), and confidence (one of low, medium, high), the `_build_frontmatter` function should produce a dictionary containing exactly the keys: `title`, `type`, `sources`, `related`, `created`, `updated`, `confidence`, where `created` and `updated` are valid ISO 8601 timestamps.

**Validates: Requirements 3.2, 7.1**

### Property 3: Kebab-case filename generation

*For any* non-empty string title, the `_to_kebab_case` function should produce a string that matches the pattern `^[a-z0-9]+(-[a-z0-9]+)*$` (lowercase alphanumeric segments separated by single hyphens, no leading/trailing hyphens, no consecutive hyphens).

**Validates: Requirements 3.8, 7.2**

### Property 4: Frontmatter serialization round-trip

*For any* valid `WikiFrontmatter` object, serializing it to a YAML frontmatter string and then parsing that string back should produce an object equal to the original. Additionally, serializing the parsed result should produce a string byte-identical to the first serialization (idempotent serialization): `serialize(parse(serialize(fm))) === serialize(fm)`.

**Validates: Requirements 8.1, 8.2, 8.3**

### Property 5: Wikilink parsing round-trip

*For any* markdown string containing valid `[[page-name]]` wikilinks, parsing the wikilinks and then serializing them back into the content should produce a string identical to the original. Non-wikilink bracket patterns (single brackets, empty brackets `[[]]`, nested brackets) should be left unmodified by the parse-serialize cycle.

**Validates: Requirements 9.1, 9.2, 9.3, 9.4**

### Property 6: Orphan page detection correctness

*For any* set of wiki pages with wikilink references between them, the orphan detection algorithm should flag a page as orphan if and only if no other page in the set contains a wikilink pointing to it. The index page is excluded from orphan detection.

**Validates: Requirements 6.2**

### Property 7: Broken wikilink detection correctness

*For any* set of wiki pages with wikilink references, the broken link detection algorithm should flag a wikilink as broken if and only if the referenced page slug does not exist in the set of known page slugs.

**Validates: Requirements 6.3**

### Property 8: Stale page detection correctness

*For any* wiki page metadata with an `updated` timestamp and any reference date representing "now", the stale detection algorithm should flag the page as stale if and only if the difference between "now" and the `updated` timestamp exceeds 90 days.

**Validates: Requirements 6.5**

### Property 9: Index search filter correctness

*For any* list of index entries (each with title and type) and any search string, every entry in the filtered result should contain the search string as a case-insensitive substring of its title or match the search string as a type. No entry matching the criteria should be excluded from the result.

**Validates: Requirements 4.5**

### Property 10: S3 key construction enforces user namespace and type structure

*For any* user ID, page type, and page slug, the constructed S3 key for the Wiki Store should start with `{userId}/wiki/` and contain the page type as a path segment (`sources/`, `entities/`, `concepts/`, or `synthesis/`). For any user ID and source ID, the constructed S3 key for the Raw Store should start with `{userId}/raw/`.

**Validates: Requirements 7.3, 11.1, 11.2**

### Property 11: Log entry construction includes all required fields

*For any* valid operation type (one of ingest, query, lint, page_create, page_update), user ID, and summary dictionary, the constructed log entry should contain the keys: `operationType`, `timestamp`, `userId`, and `summary`, where `timestamp` is a valid ISO 8601 string and `userId` matches the input user ID.

**Validates: Requirements 10.1, 11.3**

## Error Handling

### API Layer Errors

| HTTP Status | Condition | Response Body |
|---|---|---|
| 400 Bad Request | Invalid file format, missing required fields, malformed request | `{ "error": "VALIDATION_ERROR", "message": "<specific message>" }` |
| 401 Unauthorized | Missing or invalid JWT token | Returned by API Gateway Cognito Authorizer |
| 404 Not Found | Wiki page or source not found | `{ "error": "NOT_FOUND", "message": "Page {type}/{slug} not found" }` |
| 413 Payload Too Large | File exceeds 10 MB limit | `{ "error": "FILE_TOO_LARGE", "message": "File size exceeds 10 MB limit" }` |
| 500 Internal Server Error | Unexpected Lambda error | `{ "error": "INTERNAL_ERROR", "message": "An unexpected error occurred" }` |
| 502 Bad Gateway | Bedrock invocation failure | `{ "error": "AI_SERVICE_ERROR", "message": "Failed to process with AI service" }` |
| 504 Gateway Timeout | Lambda timeout (ingestion of large documents) | `{ "error": "TIMEOUT", "message": "Operation timed out. Try again or use a smaller document." }` |

### Lambda Error Handling Strategy

Each Lambda handler follows a consistent pattern:

```python
import json
import logging
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

def handler(event, context):
    try:
        user_id = event['requestContext']['authorizer']['claims']['sub']
        # ... business logic ...
        return response(200, result)
    except KeyError as e:
        logger.error(f"Missing required field: {e}")
        return response(400, {"error": "VALIDATION_ERROR", "message": f"Missing required field: {e}"})
    except ClientError as e:
        error_code = e.response['Error']['Code']
        if error_code == 'NoSuchKey':
            return response(404, {"error": "NOT_FOUND", "message": "Resource not found"})
        logger.exception("AWS service error")
        return response(500, {"error": "INTERNAL_ERROR", "message": "An unexpected error occurred"})
    except Exception:
        logger.exception("Unhandled error")
        return response(500, {"error": "INTERNAL_ERROR", "message": "An unexpected error occurred"})

def response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS"
        },
        "body": json.dumps(body)
    }
```

### Bedrock Error Handling

The Wiki Engine wraps all Bedrock calls with retry logic and graceful degradation:

- **Throttling (ThrottlingException)**: Retry with exponential backoff (3 attempts, 1s/2s/4s delays).
- **Model not available**: Log the error, return a user-friendly message suggesting retry later.
- **Malformed LLM output**: If the LLM response doesn't match the expected structure (e.g., missing frontmatter fields), log the raw response and return a partial result with a warning.
- **Timeout**: Bedrock calls use a 60-second timeout. If exceeded, the operation fails with a clear error message.

### Frontend Error Handling

- **Network errors**: Display a toast notification with retry option.
- **401 responses**: Clear sessionStorage and redirect to Cognito Hosted UI.
- **4xx errors**: Display the error message from the API response.
- **5xx errors**: Display a generic "Something went wrong" message with a retry button.
- **Parsing errors**: If frontmatter or wikilink parsing fails, render the raw markdown content with a warning banner.

## Testing Strategy

### Testing Approach

The project uses a dual testing approach:

1. **Property-based tests** — Verify universal correctness properties across randomly generated inputs. Used for parsers, validators, and pure logic functions where behavior varies meaningfully with input.
2. **Unit tests** — Verify specific examples, edge cases, and integration points with concrete test data.
3. **Integration tests** — Verify end-to-end behavior with mocked AWS services (moto for S3/DynamoDB, mocked Bedrock responses).

### Frontend Tests (Vitest + fast-check)

**Property-based tests** (using [fast-check](https://github.com/dubzzz/fast-check) for JavaScript/TypeScript):

| Test | Property | Library | Min Iterations |
|---|---|---|---|
| Frontmatter round-trip | Property 4 | fast-check | 100 |
| Wikilink round-trip | Property 5 | fast-check | 100 |
| Index search filter | Property 9 | fast-check | 100 |

Each property test is tagged with a comment:
```typescript
// Feature: second-brain, Property 4: Frontmatter serialization round-trip
// Feature: second-brain, Property 5: Wikilink parsing round-trip
// Feature: second-brain, Property 9: Index search filter correctness
```

**Unit tests** (Vitest):
- `auth.js`: Token storage, redirect logic, expiry detection
- `WikiPage.jsx`: Renders markdown with metadata panel
- `WikilinkRenderer.jsx`: Renders wikilinks as clickable links
- `UploadForm.jsx`: File type/size validation UI feedback
- `LintReport.jsx`: Categorized issue display
- `ActivityLog.jsx`: Reverse chronological display with pagination

### Backend Tests (pytest + Hypothesis)

**Property-based tests** (using [Hypothesis](https://hypothesis.readthedocs.io/) for Python):

| Test | Property | Library | Min Iterations |
|---|---|---|---|
| Upload validation | Property 1 | Hypothesis | 100 |
| Frontmatter builder | Property 2 | Hypothesis | 100 |
| Kebab-case generation | Property 3 | Hypothesis | 100 |
| Orphan detection | Property 6 | Hypothesis | 100 |
| Broken link detection | Property 7 | Hypothesis | 100 |
| Stale page detection | Property 8 | Hypothesis | 100 |
| S3 key construction | Property 10 | Hypothesis | 100 |
| Log entry construction | Property 11 | Hypothesis | 100 |

Each property test is tagged with a comment:
```python
# Feature: second-brain, Property 1: Upload validation accepts only valid files
# Feature: second-brain, Property 2: Frontmatter builder produces all required fields
# ...
```

**Unit tests** (pytest):
- Ingest handler: Upload flow with mocked S3/DynamoDB (moto)
- Query handler: Page retrieval, search, question answering with mocked Bedrock
- Lint handler: Report structure, log entry creation
- Wiki Engine: Bedrock prompt construction, page write flow

### Integration Tests

- End-to-end ingest flow: Upload → Ingest → Verify pages in S3 + metadata in DynamoDB
- Query flow: Seed wiki data → Query → Verify answer contains citations
- Lint flow: Seed wiki with known issues → Lint → Verify report accuracy
- Auth flow: Valid token → 200, invalid token → 401, OPTIONS → 200

### Infrastructure Tests

- `terraform validate` — Syntax and configuration validation
- `terraform plan` — Verify all resources are defined without errors
- Tag compliance audit: Verify all resources include required tags
- IAM policy review: Verify least-privilege permissions per Lambda role
