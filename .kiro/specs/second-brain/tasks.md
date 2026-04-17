# Implementation Plan: Second Brain

## Overview

This plan implements the Second Brain personal knowledge management platform following a dependency-driven order: infrastructure first (Terraform modules), then backend Lambda functions with the shared Wiki Engine, then the React frontend, and finally wiring everything together. Property-based tests use fast-check (frontend) and Hypothesis (backend). Each task builds incrementally on previous tasks so there is no orphaned code.

## Tasks

- [x] 1. Project scaffolding and shared utilities
  - [x] 1.1 Create project directory structure
    - Create `infra/`, `infra/modules/`, `functions/`, `functions/shared/`, `functions/ingest/`, `functions/query/`, `functions/lint/`, and `frontend/` directories
    - Add root `.gitignore` for Python, Node, Terraform artifacts
    - Add `README.md` with project overview and local dev setup instructions
    - _Requirements: 12.1_

  - [x] 1.2 Initialize Terraform backend and root module
    - Create `infra/backend.tf` with S3 backend and DynamoDB state locking
    - Create `infra/variables.tf` with input variables: `project_name`, `environment`, `aws_region`, `owner`, `cost_center`, `model_id` (default `amazon.nova-lite-v1:0`), `max_file_size_mb` (default 10), `stale_threshold_days` (default 90)
    - Create `infra/main.tf` with AWS provider and `default_tags` block (Project, Environment, Owner, CostCenter, ManagedBy)
    - Create `infra/outputs.tf` (placeholder for stack outputs)
    - Create `infra/dev.tfvars` and `infra/prod.tfvars` with environment-specific values
    - _Requirements: 12.2, 12.3, 12.4_

  - [x] 1.3 Initialize frontend project with React, Vite, and Tailwind
    - Scaffold a Vite + React project in `frontend/`
    - Install and configure Tailwind CSS
    - Set up `frontend/src/main.jsx` as the Vite entry point
    - Set up `frontend/src/App.jsx` with placeholder React Router routes
    - _Requirements: 4.1_

  - [x] 1.4 Initialize backend Python project structure
    - Create `functions/shared/__init__.py` and `functions/shared/wiki_engine.py` (empty class skeleton)
    - Create `functions/ingest/handler.py`, `functions/query/handler.py`, `functions/lint/handler.py` with placeholder handler functions
    - Create `functions/requirements.txt` with `boto3`, `hypothesis`, `pytest`, `moto[s3,dynamodb]`
    - _Requirements: 12.1_

- [x] 2. Terraform infrastructure — Auth module
  - [x] 2.1 Create the Cognito auth module
    - Create `infra/modules/auth/main.tf` defining: `aws_cognito_user_pool` with email-based sign-up and password policy, `aws_cognito_user_pool_client` with implicit OAuth flow (no secret), scopes openid/email/profile, `aws_cognito_user_pool_domain` for hosted sign-in UI
    - Configure callback/logout URLs for both `http://localhost:*` (dev) and the CloudFront distribution URL (prod)
    - Create `infra/modules/auth/variables.tf` and `infra/modules/auth/outputs.tf` (export user pool ID, client ID, domain, pool ARN)
    - _Requirements: 1.1, 1.2, 12.1_

  - [x] 2.2 Create the API Gateway Cognito Authorizer
    - In the auth module, define `aws_api_gateway_authorizer` of type `COGNITO_USER_POOLS` attached to the REST API
    - Ensure CORS preflight OPTIONS methods do not require authorization
    - Export the authorizer ID for use by the API module
    - _Requirements: 1.1, 1.5, 1.6, 12.1_

- [x] 3. Terraform infrastructure — Storage module
  - [x] 3.1 Create the storage module for S3 buckets
    - Create `infra/modules/storage/main.tf` defining three S3 buckets: Raw Store (`second-brain-raw-{env}`), Wiki Store (`second-brain-wiki-{env}`), Frontend hosting (`second-brain-frontend-{env}`)
    - Enable versioning on Raw Store and Wiki Store buckets
    - Block all public access on all buckets
    - Create `infra/modules/storage/variables.tf` and `infra/modules/storage/outputs.tf` (export bucket names, ARNs, frontend bucket regional domain)
    - _Requirements: 2.2, 11.1, 11.2, 12.1_

  - [x] 3.2 Create the DynamoDB table in the storage module
    - Define `aws_dynamodb_table` for the Metadata Store with composite primary key (PK as partition key, SK as sort key)
    - Define GSI1 with partition key PK and sort key GSI1SK, projection ALL
    - Set billing mode to PAY_PER_REQUEST
    - Export table name and ARN
    - _Requirements: 10.2, 10.4, 11.3, 12.1_

- [x] 4. Terraform infrastructure — Compute module
  - [x] 4.1 Create Lambda functions and IAM roles
    - Create `infra/modules/compute/main.tf` defining three Lambda functions: Ingest, Query, Lint (Python 3.12 runtime, 15-min timeout for Ingest, 5-min for Query/Lint)
    - Define least-privilege IAM execution roles per Lambda: Ingest gets S3 read/write (Raw + Wiki), DynamoDB read/write, Bedrock InvokeModel; Query gets S3 read (Wiki), DynamoDB read/write, Bedrock InvokeModel; Lint gets S3 read (Wiki), DynamoDB read/write, Bedrock InvokeModel
    - Pass environment variables to each Lambda: `METADATA_TABLE`, `RAW_BUCKET`, `WIKI_BUCKET`, `MODEL_ID`, `MAX_FILE_SIZE_MB`, `STALE_THRESHOLD_DAYS`
    - Create `infra/modules/compute/variables.tf` and `infra/modules/compute/outputs.tf` (export Lambda function ARNs, invoke ARNs)
    - _Requirements: 3.10, 12.1, 12.4, 12.5_

- [x] 5. Terraform infrastructure — API and CDN modules
  - [x] 5.1 Create the API Gateway module
    - Create `infra/modules/api/main.tf` defining the REST API with all resources and methods matching the design: `POST /sources/upload`, `POST /sources/{sourceId}/ingest`, `GET /wiki/index`, `GET /wiki/pages/{type}/{slug}`, `GET /wiki/search`, `POST /wiki/query`, `POST /wiki/synthesis`, `POST /wiki/lint`, `GET /logs`
    - Attach the Cognito Authorizer to all methods except OPTIONS
    - Configure CORS (OPTIONS methods with appropriate headers, no auth required)
    - Configure Lambda proxy integrations for each endpoint
    - Create `infra/modules/api/variables.tf` and `infra/modules/api/outputs.tf` (export API URL, stage name)
    - _Requirements: 1.1, 1.5, 1.6, 12.1_

  - [x] 5.2 Create the CloudFront CDN module
    - Create `infra/modules/cdn/main.tf` defining CloudFront distribution with Origin Access Control (OAC) pointing to the frontend S3 bucket
    - Configure HTTPS redirect, gzip compression, CachingOptimized cache policy
    - Add custom error responses for 403 and 404 → `/index.html` with 200 status (SPA routing)
    - Add S3 bucket policy granting CloudFront OAC read access
    - Create `infra/modules/cdn/variables.tf` and `infra/modules/cdn/outputs.tf` (export CloudFront URL, distribution ID)
    - _Requirements: 12.1_

  - [x] 5.3 Wire all Terraform modules together in root main.tf
    - In `infra/main.tf`, instantiate all modules (auth, storage, compute, api, cdn) and pass outputs between them
    - Populate `infra/outputs.tf` with CloudFront URL, API URL, bucket names, Cognito user pool ID, client ID, domain
    - Run `terraform validate` to confirm configuration is syntactically valid
    - _Requirements: 12.1, 12.2, 12.3_

- [x] 6. Checkpoint — Validate infrastructure
  - Ensure `terraform validate` passes with no errors. Ask the user if questions arise.

- [ ] 7. Backend — Shared Wiki Engine
  - [x] 7.1 Implement WikiEngine core class and helpers
    - In `functions/shared/wiki_engine.py`, implement the `WikiEngine` class with `__init__` accepting `user_id`, `bedrock_client`, `s3_client`, `ddb_resource`
    - Implement `_invoke_bedrock(prompt, system_prompt)` with retry logic (3 attempts, exponential backoff for ThrottlingException), 60-second timeout, and graceful error handling
    - Implement `_build_frontmatter(title, type, sources, related, confidence)` returning a dict with all required fields including auto-generated `created` and `updated` ISO 8601 timestamps
    - Implement `_to_kebab_case(name)` converting any title string to lowercase alphanumeric segments separated by single hyphens
    - Implement `_write_wiki_page(page_type, slug, frontmatter, body)` that serializes frontmatter + body to markdown, writes to Wiki Store S3 (`{user_id}/wiki/{type}/{slug}.md`), and upserts metadata in DynamoDB
    - _Requirements: 3.2, 3.5, 3.8, 3.9, 3.10, 7.1, 7.2, 7.3, 7.4, 11.2, 11.5_

  - [x] 7.2 Implement WikiEngine page generation methods
    - Implement `generate_source_page(raw_content, raw_s3_key)` that invokes Bedrock to summarize the document, extract entities and concepts, and produce a Source_Page with proper frontmatter and wikilinks
    - Implement `create_or_update_entity_page(entity_name, context, source_slug)` that creates a new Entity_Page or merges new information into an existing one
    - Implement `create_or_update_concept_page(concept_name, context, source_slug)` that creates a new Concept_Page or merges new information into an existing one
    - Implement `create_synthesis_page(title, content, citations)` that creates a Synthesis_Page from a query answer
    - _Requirements: 3.1, 3.3, 3.4, 3.5, 5.5, 5.6_

  - [x] 7.3 Implement WikiEngine index and logging methods
    - Implement `update_index(pages_changed)` that upserts page entries in DynamoDB for the master index
    - Implement `append_log(operation, summary)` that writes a Log_Entry to DynamoDB with operation type, ISO 8601 timestamp, user ID, and summary
    - _Requirements: 3.6, 3.7, 10.1, 10.2, 10.4_

  - [x]* 7.4 Write property tests for WikiEngine helpers (Hypothesis)
    - **Property 1: Upload validation accepts only valid files** — generate arbitrary filenames and sizes, verify acceptance iff extension ∈ {.txt, .md, .pdf, .html} AND size ≤ 10 MB
    - **Validates: Requirements 2.4, 2.5, 2.6**

  - [x]* 7.5 Write property tests for frontmatter builder (Hypothesis)
    - **Property 2: Frontmatter builder produces all required fields** — generate valid title, type, sources, related, confidence combinations, verify output dict contains exactly the keys: title, type, sources, related, created, updated, confidence with valid ISO 8601 timestamps
    - **Validates: Requirements 3.2, 7.1**

  - [x]* 7.6 Write property test for kebab-case generation (Hypothesis)
    - **Property 3: Kebab-case filename generation** — generate arbitrary non-empty strings, verify output matches `^[a-z0-9]+(-[a-z0-9]+)*$`
    - **Validates: Requirements 3.8, 7.2**

  - [x] 7.7 Write property test for S3 key construction (Hypothesis)
    - **Property 10: S3 key construction enforces user namespace and type structure** — generate arbitrary user IDs, page types, and slugs, verify Wiki Store keys start with `{userId}/wiki/` and contain the type as a path segment, and Raw Store keys start with `{userId}/raw/`
    - **Validates: Requirements 7.3, 11.1, 11.2**

  - [x]* 7.8 Write property test for log entry construction (Hypothesis)
    - **Property 11: Log entry construction includes all required fields** — generate valid operation types, user IDs, and summary dicts, verify output contains keys: operationType, timestamp, userId, summary with valid ISO 8601 timestamp and matching userId
    - **Validates: Requirements 10.1, 11.3**

- [ ] 8. Backend — Ingest Service Lambda
  - [x] 8.1 Implement upload handler
    - In `functions/ingest/handler.py`, implement `upload_handler(event, context)` that extracts user ID from `event.requestContext.authorizer.claims.sub`, validates file format (.txt, .md, .pdf, .html) and size (≤ 10 MB from env var), stores file in Raw Store under `{user_id}/raw/{uuid}_{filename}`, records upload metadata in DynamoDB, and returns `{ sourceId, filename, uploadedAt }`
    - Implement the consistent error handling pattern (400 for validation, 413 for size, 500 for unexpected errors) with CORS headers
    - _Requirements: 2.1, 2.3, 2.4, 2.5, 2.6, 11.1, 11.5_

  - [x] 8.2 Implement ingest handler
    - Implement `ingest_handler(event, context)` that reads the raw file from Raw Store, extracts text content (plain read for .txt/.md, parsing for .pdf/.html), invokes WikiEngine to generate source page, create/update entity and concept pages, update the index, and append a log entry
    - Return `{ pagesCreated: [...], pagesUpdated: [...] }`
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.9_

  - [x] 8.3 Implement save synthesis handler
    - Implement `save_synthesis_handler(event, context)` that receives answer text and citations, invokes WikiEngine to create a Synthesis_Page, updates the index, appends a log entry, and returns `{ pageSlug, pageType }`
    - _Requirements: 5.5, 5.6_

  - [x] 8.4 Write unit tests for Ingest Service handlers
    - Test upload flow with mocked S3/DynamoDB (moto): valid file upload, invalid format rejection, oversized file rejection
    - Test ingest flow with mocked Bedrock responses: verify pages created in S3 and metadata in DynamoDB
    - Test synthesis save flow
    - _Requirements: 2.1, 2.4, 2.5, 2.6, 3.1, 5.5_

- [ ] 9. Backend — Query Service Lambda
  - [x] 9.1 Implement index and page retrieval handlers
    - In `functions/query/handler.py`, implement `get_index_handler` that queries DynamoDB for all page records for the user, groups by type, and returns categorized lists
    - Implement `get_page_handler` that reads markdown from Wiki Store (`{user_id}/wiki/{type}/{slug}.md`) and returns raw content plus metadata from DynamoDB
    - Implement `search_handler` that queries the GSI1 to filter pages by title prefix and type
    - _Requirements: 4.1, 4.2, 4.5, 11.5_

  - [x] 9.2 Implement query and logs handlers
    - Implement `query_handler` that searches DynamoDB for relevant pages based on question keywords, reads top-N page contents from Wiki Store, invokes Bedrock with the question + retrieved context, and returns `{ answer, citations }`
    - Implement `get_logs_handler` that queries DynamoDB for log entries in reverse chronological order with pagination support (limit, nextToken, type filter)
    - _Requirements: 5.1, 5.2, 5.3, 10.2, 10.3_

  - [x] 9.3 Write unit tests for Query Service handlers
    - Test index retrieval with seeded DynamoDB data (moto)
    - Test page retrieval with seeded S3 content
    - Test search filtering
    - Test query handler with mocked Bedrock response: verify answer contains citations
    - Test logs pagination
    - _Requirements: 4.1, 4.2, 4.5, 5.1, 5.2, 5.3, 10.3_

- [ ] 10. Backend — Lint Service Lambda
  - [x] 10.1 Implement lint handler
    - In `functions/lint/handler.py`, implement `lint_handler` that lists all wiki pages from DynamoDB, reads page contents from S3, builds a link graph from wikilinks, detects orphan pages (no incoming links, excluding index), detects broken wikilinks (references to non-existent slugs), checks for stale pages (updated > 90 days ago from env var), invokes Bedrock to check for contradictions between related pages, appends a log entry, and returns `{ orphans, brokenLinks, contradictions, stale }`
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.8, 11.5_

  - [x]* 10.2 Write property tests for lint detection algorithms (Hypothesis)
    - **Property 6: Orphan page detection correctness** — generate sets of wiki pages with wikilink references, verify a page is flagged as orphan iff no other page links to it (index excluded)
    - **Validates: Requirements 6.2**

  - [x]* 10.3 Write property test for broken link detection (Hypothesis)
    - **Property 7: Broken wikilink detection correctness** — generate sets of wiki pages with wikilinks, verify a wikilink is flagged as broken iff the referenced slug does not exist in the known page set
    - **Validates: Requirements 6.3**

  - [x]* 10.4 Write property test for stale page detection (Hypothesis)
    - **Property 8: Stale page detection correctness** — generate page metadata with updated timestamps and reference dates, verify a page is flagged as stale iff the difference exceeds 90 days
    - **Validates: Requirements 6.5**

  - [x]* 10.5 Write unit tests for Lint Service handler
    - Test lint flow with seeded wiki data containing known orphans, broken links, and stale pages (moto)
    - Verify report structure matches expected categories
    - Verify log entry is created
    - _Requirements: 6.1, 6.2, 6.3, 6.5, 6.6, 6.8_

- [x] 11. Checkpoint — Validate backend
  - Ensure all backend tests pass (`pytest`). Ask the user if questions arise.

- [ ] 12. Frontend — Auth and API client
  - [x] 12.1 Implement Cognito auth helper
    - Create `frontend/src/auth.js` with functions: `login()` (redirect to Cognito Hosted UI), `logout()` (clear sessionStorage, redirect to Cognito logout), `getToken()` (retrieve ID token from sessionStorage), `isAuthenticated()` (check for valid non-expired token), `handleCallback()` (parse ID token from URL fragment after Cognito redirect and store in sessionStorage)
    - Configure Cognito domain, client ID, and redirect URIs from environment variables
    - _Requirements: 1.2, 1.3, 1.4_

  - [x] 12.2 Implement API client
    - Create `frontend/src/api/client.js` with a fetch/axios wrapper that attaches `Authorization: Bearer {token}` header to every request
    - Handle 401 responses by clearing sessionStorage and redirecting to Cognito sign-in
    - Handle network errors with user-friendly error objects
    - Define API methods for all endpoints: `uploadSource`, `triggerIngest`, `getIndex`, `getPage`, `searchPages`, `queryWiki`, `saveSynthesis`, `triggerLint`, `getLogs`
    - _Requirements: 1.1, 1.3, 1.4, 1.5_

- [ ] 13. Frontend — Parsers (frontmatter and wikilinks)
  - [x] 13.1 Implement frontmatter parser and serializer
    - Create `frontend/src/parsers/frontmatter.ts` with `parseFrontmatter(markdown)` that splits on `---` delimiters, parses YAML into a `WikiFrontmatter` typed object, and returns `{ frontmatter, body }`
    - Implement `serializeFrontmatter(page)` that converts a `ParsedWikiPage` back into a markdown string with `---` delimited YAML frontmatter followed by the body
    - _Requirements: 8.1, 8.2, 8.4_

  - [x] 13.2 Implement wikilink parser and serializer
    - Create `frontend/src/parsers/wikilinks.ts` with `parseWikilinks(content)` that extracts all `[[page-name]]` patterns returning `WikilinkMatch[]` with fullMatch, pageName, startIndex, endIndex
    - Implement `serializeWikilinks(content, links)` that replaces page name references with `[[page-name]]` notation
    - Implement `renderWikilinks(content)` that returns an array of strings and React elements with wikilinks as clickable `<a>` tags
    - Ignore invalid patterns: single brackets, empty brackets `[[]]`, nested brackets
    - _Requirements: 9.1, 9.2, 9.3, 9.4_

  - [x] 13.3 Write property test for frontmatter round-trip (fast-check)
    - **Property 4: Frontmatter serialization round-trip** — generate valid WikiFrontmatter objects, verify `parse(serialize(fm))` equals the original and `serialize(parse(serialize(fm)))` is byte-identical to `serialize(fm)`
    - **Validates: Requirements 8.1, 8.2, 8.3**

  - [x] 13.4 Write property test for wikilink round-trip (fast-check)
    - **Property 5: Wikilink parsing round-trip** — generate markdown strings with valid `[[page-name]]` wikilinks, verify `serialize(parse(content))` produces identical output, and non-wikilink bracket patterns are left unmodified
    - **Validates: Requirements 9.1, 9.2, 9.3, 9.4**

- [x] 14. Frontend — Layout and protected routing
  - [x] 14.1 Implement Layout and ProtectedRoute components
    - Create `frontend/src/components/Layout.jsx` with a navigation sidebar containing links to Dashboard, Wiki, Upload, Query, Lint, and Logs pages
    - Create `frontend/src/components/ProtectedRoute.jsx` that checks `isAuthenticated()` and redirects to Cognito Hosted UI if not authenticated
    - Wire `App.jsx` with React Router routes wrapped in `ProtectedRoute`, using `Layout` as the shell
    - _Requirements: 1.2, 1.4_

- [ ] 15. Frontend — Wiki browsing components
  - [x] 15.1 Implement IndexPage and SearchBar
    - Create `frontend/src/components/wiki/IndexPage.jsx` that fetches the wiki index via the API client, displays pages grouped by type (sources, entities, concepts, synthesis) as categorized lists, and renders each entry as a clickable link
    - Create `frontend/src/components/wiki/SearchBar.jsx` with a text input that filters index entries by title (case-insensitive substring) and type
    - _Requirements: 4.1, 4.5_

  - [x] 15.2 Implement WikiPage, MetadataPanel, and WikilinkRenderer
    - Create `frontend/src/components/wiki/WikiPage.jsx` that fetches a page by type/slug, parses frontmatter, and renders the markdown body with a metadata panel
    - Create `frontend/src/components/wiki/MetadataPanel.jsx` that displays frontmatter fields (title, type, sources, related, created, updated, confidence) in a structured panel
    - Create `frontend/src/components/wiki/WikilinkRenderer.jsx` that uses `renderWikilinks()` to replace `[[page-name]]` with clickable React Router `<Link>` elements navigating to the referenced wiki page
    - _Requirements: 4.2, 4.3, 4.4, 8.1, 8.4, 9.1_

  - [x] 15.3 Write property test for index search filter (fast-check)
    - **Property 9: Index search filter correctness** — generate lists of index entries with title and type, and a search string, verify every entry in the filtered result contains the search string as a case-insensitive substring of title or matches as type, and no matching entry is excluded
    - **Validates: Requirements 4.5**

  - [x] 15.4 Create WikiBrowserPage
    - Create `frontend/src/pages/WikiBrowserPage.jsx` composing IndexPage, SearchBar, and WikiPage into a split-pane layout (index list on the left, page viewer on the right)
    - _Requirements: 4.1, 4.2, 4.3_

- [x] 16. Frontend — Upload and ingest components
  - [x] 16.1 Implement UploadForm and IngestStatus
    - Create `frontend/src/components/ingest/UploadForm.jsx` with drag-and-drop file upload, client-side validation for file type (.txt, .md, .pdf, .html) and size (≤ 10 MB), and a submit button that calls the upload API
    - Create `frontend/src/components/ingest/IngestStatus.jsx` that displays upload confirmation (filename, timestamp) and provides a button to trigger ingestion, showing progress and results (pages created/updated)
    - _Requirements: 2.1, 2.4, 2.5, 2.6, 2.7, 3.1_

  - [x] 16.2 Create UploadPage
    - Create `frontend/src/pages/UploadPage.jsx` composing UploadForm and IngestStatus into a cohesive upload-and-ingest workflow page
    - _Requirements: 2.1, 2.7_

- [x] 17. Frontend — Query components
  - [x] 17.1 Implement QueryInput, QueryResult, and SaveSynthesis
    - Create `frontend/src/components/query/QueryInput.jsx` with a text area for natural language questions and a submit button
    - Create `frontend/src/components/query/QueryResult.jsx` that displays the answer with wikilink citations rendered as clickable links using WikilinkRenderer
    - Create `frontend/src/components/query/SaveSynthesis.jsx` with a button to save the current answer as a Synthesis_Page via the API, showing confirmation on success
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

  - [x] 17.2 Create QueryPage
    - Create `frontend/src/pages/QueryPage.jsx` composing QueryInput, QueryResult, and SaveSynthesis into a query workflow page
    - _Requirements: 5.1, 5.4_

- [x] 18. Frontend — Lint components
  - [x] 18.1 Implement LintTrigger and LintReport
    - Create `frontend/src/components/lint/LintTrigger.jsx` with a button to start a lint scan via the API, showing a loading state during the scan
    - Create `frontend/src/components/lint/LintReport.jsx` that displays the lint report categorized by issue type (orphans, broken links, contradictions, stale content) with clickable links to each affected wiki page
    - _Requirements: 6.1, 6.6, 6.7_

  - [x] 18.2 Create LintPage
    - Create `frontend/src/pages/LintPage.jsx` composing LintTrigger and LintReport
    - _Requirements: 6.1, 6.7_

- [x] 19. Frontend — Logs and Dashboard
  - [x] 19.1 Implement ActivityLog component
    - Create `frontend/src/components/logs/ActivityLog.jsx` that fetches log entries via the API, displays them in reverse chronological order, and supports pagination (load more / next page)
    - _Requirements: 10.2, 10.3_

  - [x] 19.2 Create LogsPage and DashboardPage
    - Create `frontend/src/pages/LogsPage.jsx` wrapping ActivityLog
    - Create `frontend/src/pages/DashboardPage.jsx` as the landing page after login with a welcome message and quick links to Wiki, Upload, Query, and Lint sections
    - _Requirements: 10.3_

- [x] 20. Checkpoint — Validate frontend
  - Ensure the frontend builds without errors (`npm run build` in `frontend/`). Ensure all frontend tests pass (`npx vitest --run`). Ask the user if questions arise.

- [ ] 21. Integration wiring and final validation
  - [x] 21.1 Wire frontend environment configuration
    - Configure Vite environment variables for Cognito domain, client ID, redirect URI, and API Gateway base URL
    - Ensure the API client reads the base URL from the environment config
    - Ensure the auth helper reads Cognito settings from the environment config
    - _Requirements: 1.2, 1.3_

  - [x] 21.2 Write backend integration tests
    - Test end-to-end ingest flow: upload → ingest → verify pages in S3 + metadata in DynamoDB (using moto)
    - Test query flow: seed wiki data → query → verify answer contains citations
    - Test lint flow: seed wiki with known issues → lint → verify report accuracy
    - Test auth flow: valid token → 200, invalid token → 401, OPTIONS → 200
    - _Requirements: 1.1, 1.5, 2.1, 3.1, 5.1, 6.1_

- [x] 22. Final checkpoint — Ensure all tests pass
  - Run `terraform validate` in `infra/`. Run `pytest` in `functions/`. Run `npx vitest --run` in `frontend/`. Ensure all tests pass. Ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation at infrastructure, backend, and frontend boundaries
- Property tests validate universal correctness properties from the design document (Properties 1–11)
- Backend property tests use Hypothesis (Python); frontend property tests use fast-check (TypeScript)
- Infrastructure is ordered by dependency: auth → storage → compute → api/cdn → wiring
- Backend is ordered: shared library → ingest → query → lint
- Frontend is ordered: auth/api → parsers → layout → wiki → upload → query → lint → logs
