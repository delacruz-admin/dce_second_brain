# Requirements Document

## Introduction

Second Brain is an AWS-native personal knowledge management platform based on Andrej Karpathy's LLM Wiki pattern. Users feed raw source material (articles, papers, notes, transcripts) into the system, and an LLM compiles them into a structured, cross-referenced wiki with summaries, entity pages, concept pages, and synthesis documents. The platform replaces the local Obsidian + CLI agent approach with a cloud-hosted web application accessible via any browser.

The system follows a three-layer architecture: an immutable raw source layer (S3), an LLM-generated wiki layer (S3 + DynamoDB), and a schema/config layer that governs structure and workflows. Three core operations drive the system: Ingest (process new sources into wiki pages), Query (ask questions against the wiki), and Lint (periodic health checks for consistency and completeness).

## Glossary

- **Second_Brain**: The overall web application platform that manages the personal knowledge base.
- **Ingest_Service**: The backend service (Lambda function) responsible for processing raw source documents into structured wiki pages.
- **Query_Service**: The backend service (Lambda function) responsible for answering user questions by searching and synthesizing wiki content.
- **Lint_Service**: The backend service (Lambda function) responsible for running health checks across the wiki for contradictions, orphans, and gaps.
- **Wiki_Engine**: The core processing component that coordinates LLM calls via Amazon Bedrock to generate, update, and cross-reference wiki pages.
- **Raw_Store**: The S3 bucket that holds immutable source documents uploaded by users.
- **Wiki_Store**: The S3 bucket that holds LLM-generated wiki markdown pages organized by type (sources, entities, concepts, synthesis).
- **Metadata_Store**: The DynamoDB table that stores page metadata, cross-references, the master index, and operation logs.
- **Auth_Gateway**: The API Gateway with Cognito Authorizer that authenticates and routes all API requests.
- **Frontend_App**: The React + Vite + Tailwind single-page application served via CloudFront.
- **Wiki_Page**: A markdown document with YAML frontmatter (title, type, sources, related, created, updated, confidence) stored in the Wiki_Store.
- **Wikilink**: A cross-reference between wiki pages using the `[[page-name]]` notation.
- **Frontmatter**: YAML metadata block at the top of each wiki page containing structured fields.
- **Source_Page**: A wiki page in the `sources/` directory summarizing a single ingested raw document.
- **Entity_Page**: A wiki page in the `entities/` directory describing a person, organization, product, or tool.
- **Concept_Page**: A wiki page in the `concepts/` directory describing an idea, framework, or theory.
- **Synthesis_Page**: A wiki page in the `synthesis/` directory containing comparisons, analyses, or thematic explorations.
- **Index_Page**: The master catalog (`index.md`) listing all wiki pages, updated on every ingest operation.
- **Log_Entry**: A chronological, append-only record in the Metadata_Store capturing each operation performed.

## Requirements

### Requirement 1: User Authentication

**User Story:** As a user, I want to securely sign in to my Second Brain, so that my knowledge base is private and only accessible to me.

#### Acceptance Criteria

1. THE Auth_Gateway SHALL authenticate all API requests using Cognito JWT tokens attached as the Authorization header.
2. WHEN a user accesses the Frontend_App without a valid session token, THE Frontend_App SHALL redirect the user to the Cognito Hosted UI sign-in page.
3. WHEN the Cognito Hosted UI returns an ID token after successful authentication, THE Frontend_App SHALL store the ID token in sessionStorage.
4. WHEN a session token expires, THE Frontend_App SHALL redirect the user to the Cognito Hosted UI to re-authenticate.
5. THE Auth_Gateway SHALL reject requests with missing or invalid JWT tokens by returning HTTP 401 Unauthorized.
6. THE Auth_Gateway SHALL allow CORS preflight OPTIONS requests without requiring authorization.

### Requirement 2: Raw Source Upload

**User Story:** As a user, I want to upload source documents (articles, papers, notes, transcripts) into my raw store, so that the LLM can process them into wiki content.

#### Acceptance Criteria

1. WHEN a user submits a file through the Frontend_App upload interface, THE Ingest_Service SHALL store the file in the Raw_Store under the authenticated user's namespace with a unique key.
2. THE Raw_Store SHALL preserve uploaded files as immutable objects by enabling S3 versioning.
3. WHEN a file is uploaded, THE Ingest_Service SHALL record the upload metadata (filename, size, content type, upload timestamp, S3 key) in the Metadata_Store.
4. THE Ingest_Service SHALL accept files in the following formats: plain text (.txt), markdown (.md), PDF (.pdf), and HTML (.html).
5. IF a user uploads a file exceeding 10 MB, THEN THE Ingest_Service SHALL reject the upload and return an error message indicating the size limit.
6. IF a user uploads a file with an unsupported format, THEN THE Ingest_Service SHALL reject the upload and return an error message listing the supported formats.
7. WHEN a file is successfully uploaded, THE Frontend_App SHALL display a confirmation with the filename and timestamp.

### Requirement 3: Source Ingestion and Wiki Generation

**User Story:** As a user, I want the LLM to process my uploaded sources into structured wiki pages, so that my knowledge is organized and cross-referenced automatically.

#### Acceptance Criteria

1. WHEN a raw source document is submitted for ingestion, THE Ingest_Service SHALL invoke the Wiki_Engine to read the document and generate a Source_Page summarizing the key takeaways.
2. WHEN the Wiki_Engine generates a Source_Page, THE Wiki_Engine SHALL include YAML frontmatter with the fields: title, type (set to "source"), sources (linking to the raw file S3 key), related (list of wikilinks), created (ISO 8601 timestamp), updated (ISO 8601 timestamp), and confidence (a value from low, medium, or high).
3. WHEN the Wiki_Engine processes a source, THE Wiki_Engine SHALL identify entities (people, organizations, products, tools) mentioned in the document and create or update corresponding Entity_Pages.
4. WHEN the Wiki_Engine processes a source, THE Wiki_Engine SHALL identify concepts (ideas, frameworks, theories) mentioned in the document and create or update corresponding Concept_Pages.
5. WHEN the Wiki_Engine creates or updates a wiki page, THE Wiki_Engine SHALL insert wikilinks to related pages using the `[[page-name]]` notation.
6. WHEN the Wiki_Engine completes an ingestion, THE Wiki_Engine SHALL update the Index_Page to include entries for all newly created or modified pages.
7. WHEN the Wiki_Engine completes an ingestion, THE Wiki_Engine SHALL append a Log_Entry to the Metadata_Store recording the operation type, timestamp, source file reference, and list of pages created or modified.
8. THE Wiki_Engine SHALL use kebab-case filenames matching the concept or entity name for all generated wiki pages.
9. WHEN the Wiki_Engine updates an existing wiki page, THE Wiki_Engine SHALL update the "updated" field in the frontmatter to the current ISO 8601 timestamp.
10. THE Wiki_Engine SHALL invoke Amazon Bedrock using the model ID stored in the environment configuration, defaulting to `amazon.nova-lite-v1:0`.

### Requirement 4: Wiki Browsing and Navigation

**User Story:** As a user, I want to browse my wiki pages through a web interface, so that I can explore my organized knowledge base.

#### Acceptance Criteria

1. WHEN a user navigates to the wiki section of the Frontend_App, THE Frontend_App SHALL display the Index_Page as a categorized list of all wiki pages grouped by type (sources, entities, concepts, synthesis).
2. WHEN a user selects a wiki page from the index, THE Frontend_App SHALL retrieve the page from the Wiki_Store and render the markdown content with parsed YAML frontmatter displayed as structured metadata.
3. WHEN a rendered wiki page contains wikilinks, THE Frontend_App SHALL render each wikilink as a clickable hyperlink that navigates to the referenced wiki page.
4. WHEN a user views a wiki page, THE Frontend_App SHALL display the frontmatter fields (title, type, sources, related, created, updated, confidence) in a structured metadata panel.
5. THE Frontend_App SHALL provide a search input that filters the Index_Page entries by title and type.

### Requirement 5: Query the Knowledge Base

**User Story:** As a user, I want to ask natural language questions against my wiki, so that I can get synthesized answers with citations from my knowledge base.

#### Acceptance Criteria

1. WHEN a user submits a question through the Frontend_App query interface, THE Query_Service SHALL search the Index_Page and relevant wiki pages to identify content related to the question.
2. WHEN the Query_Service identifies relevant wiki pages, THE Query_Service SHALL invoke Amazon Bedrock to synthesize an answer from the retrieved content.
3. WHEN the Query_Service returns an answer, THE Query_Service SHALL include wikilink citations referencing the wiki pages used to compose the answer.
4. WHEN a user receives a query answer, THE Frontend_App SHALL render the answer with clickable wikilink citations that navigate to the referenced wiki pages.
5. WHEN a user finds a query answer valuable, THE Frontend_App SHALL provide an option to save the answer as a new Synthesis_Page in the Wiki_Store.
6. WHEN a query answer is saved as a Synthesis_Page, THE Wiki_Engine SHALL generate appropriate YAML frontmatter, update the Index_Page, and append a Log_Entry.

### Requirement 6: Wiki Lint and Health Checks

**User Story:** As a user, I want to run health checks on my wiki, so that I can identify contradictions, orphan pages, missing concepts, and stale content.

#### Acceptance Criteria

1. WHEN a user triggers a lint operation through the Frontend_App, THE Lint_Service SHALL scan all wiki pages in the Wiki_Store for the authenticated user.
2. WHEN the Lint_Service scans wiki pages, THE Lint_Service SHALL detect orphan pages (pages with no incoming wikilinks from other pages).
3. WHEN the Lint_Service scans wiki pages, THE Lint_Service SHALL detect broken wikilinks (references to pages that do not exist).
4. WHEN the Lint_Service scans wiki pages, THE Lint_Service SHALL invoke Amazon Bedrock to identify potential contradictions between related wiki pages.
5. WHEN the Lint_Service scans wiki pages, THE Lint_Service SHALL identify wiki pages where the "updated" timestamp is older than 90 days and flag them as potentially stale.
6. WHEN the Lint_Service completes a scan, THE Lint_Service SHALL return a structured report categorized by issue type (orphans, broken links, contradictions, stale content).
7. WHEN the Frontend_App receives a lint report, THE Frontend_App SHALL display the report with clickable links to each affected wiki page.
8. WHEN the Lint_Service completes a scan, THE Lint_Service SHALL append a Log_Entry recording the lint operation timestamp and summary of findings.

### Requirement 7: Wiki Page Frontmatter and Structure

**User Story:** As a user, I want every wiki page to follow a consistent structure with YAML frontmatter, so that metadata is machine-readable and pages are uniformly organized.

#### Acceptance Criteria

1. THE Wiki_Engine SHALL generate every Wiki_Page with a YAML frontmatter block containing the fields: title (string), type (one of: source, entity, concept, synthesis), sources (list of raw file S3 keys), related (list of wikilink references), created (ISO 8601 timestamp), updated (ISO 8601 timestamp), and confidence (one of: low, medium, high).
2. THE Wiki_Engine SHALL use kebab-case filenames derived from the page title for all wiki pages.
3. THE Wiki_Engine SHALL organize wiki pages into subdirectories by type: `sources/`, `entities/`, `concepts/`, and `synthesis/`.
4. WHEN the Wiki_Engine generates markdown content, THE Wiki_Engine SHALL use `[[page-name]]` notation for all cross-references to other wiki pages.

### Requirement 8: Frontmatter Parsing and Rendering (Round-Trip)

**User Story:** As a developer, I want the frontmatter parser and serializer to be correct and lossless, so that wiki page metadata is never corrupted during read-write cycles.

#### Acceptance Criteria

1. WHEN a Wiki_Page with YAML frontmatter is read from the Wiki_Store, THE Frontend_App SHALL parse the frontmatter into a structured object containing all defined fields.
2. THE Frontmatter_Serializer SHALL format structured frontmatter objects back into valid YAML frontmatter blocks with correct delimiters (`---`).
3. FOR ALL valid frontmatter objects, parsing the serialized output and then serializing again SHALL produce byte-identical output to the first serialization (round-trip property).
4. WHEN the frontmatter contains a "related" field with wikilink references, THE Frontend_App SHALL parse each wikilink into a navigable reference.

### Requirement 9: Wikilink Parsing and Rendering (Round-Trip)

**User Story:** As a developer, I want the wikilink parser to correctly identify and render all cross-references in wiki content, so that navigation between pages is reliable.

#### Acceptance Criteria

1. WHEN markdown content contains `[[page-name]]` patterns, THE Wikilink_Parser SHALL extract each wikilink and return the referenced page name.
2. THE Wikilink_Serializer SHALL format page name references back into valid `[[page-name]]` notation.
3. FOR ALL markdown content containing wikilinks, parsing then serializing the wikilinks SHALL produce content identical to the original (round-trip property).
4. WHEN markdown content contains text that resembles but is not a valid wikilink (e.g., single brackets, empty brackets, nested brackets), THE Wikilink_Parser SHALL leave the text unmodified.

### Requirement 10: Operation Logging

**User Story:** As a user, I want a chronological log of all operations performed on my wiki, so that I have a full audit trail of changes.

#### Acceptance Criteria

1. WHEN any operation (ingest, query, lint, page creation, page update) is performed, THE Wiki_Engine SHALL append a Log_Entry to the Metadata_Store with the fields: operation type, timestamp (ISO 8601), user ID, and a summary of changes.
2. THE Metadata_Store SHALL store Log_Entries in chronological order, queryable by timestamp range and operation type.
3. WHEN a user navigates to the activity log in the Frontend_App, THE Frontend_App SHALL display Log_Entries in reverse chronological order with pagination.
4. THE Metadata_Store SHALL retain all Log_Entries indefinitely as an append-only record.

### Requirement 11: Multi-Tenant Data Isolation

**User Story:** As a user, I want my knowledge base to be completely isolated from other users, so that my data remains private and secure.

#### Acceptance Criteria

1. THE Raw_Store SHALL namespace all objects under the authenticated user's Cognito user ID as a key prefix.
2. THE Wiki_Store SHALL namespace all wiki pages under the authenticated user's Cognito user ID as a key prefix.
3. THE Metadata_Store SHALL include the authenticated user's Cognito user ID as the partition key for all records.
4. THE Auth_Gateway SHALL pass the authenticated user's Cognito user ID to all Lambda functions via the request context.
5. WHEN a Lambda function accesses the Raw_Store, Wiki_Store, or Metadata_Store, THE Lambda function SHALL scope all read and write operations to the authenticated user's namespace.

### Requirement 12: Infrastructure as Code

**User Story:** As a developer, I want all AWS resources defined in Terraform, so that the infrastructure is reproducible, version-controlled, and auditable.

#### Acceptance Criteria

1. THE Terraform configuration SHALL define all AWS resources including: S3 buckets (Raw_Store, Wiki_Store, Frontend hosting), CloudFront distribution, DynamoDB table (Metadata_Store), Lambda functions, API Gateway with Cognito Authorizer, and Cognito User Pool with Client and Domain.
2. THE Terraform configuration SHALL use an S3 backend with DynamoDB state locking for remote state management.
3. THE Terraform configuration SHALL apply default tags (Project, Environment, Owner, CostCenter, ManagedBy) to all resources via the AWS provider default_tags block.
4. THE Terraform configuration SHALL store configurable values (model ID, file size limits, stale threshold days) as environment variables on Lambda functions, sourced from Terraform variables.
5. THE Terraform configuration SHALL define least-privilege IAM execution roles for each Lambda function, granting only the permissions required for that function's operations.
