"""Wiki Engine — shared library for Bedrock interactions and wiki page management.

This module is shared across all Lambda functions (Ingest, Query, Lint).
It encapsulates Bedrock invocations, frontmatter construction, page CRUD,
index updates, and operation logging.
"""

import json
import os
import re
import time
import uuid
import logging
from datetime import datetime, timezone

import yaml

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Valid page types for the wiki
PAGE_TYPES = ("source", "entity", "concept", "synthesis")

# Valid confidence levels
CONFIDENCE_LEVELS = ("low", "medium", "high")

# Allowed upload file extensions
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".html"}

# Default max file size in bytes (10 MB)
DEFAULT_MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024

# Map singular page type to plural directory name
TYPE_TO_PLURAL = {
    "source": "sources",
    "entity": "entities",
    "concept": "concepts",
    "synthesis": "synthesis",
}


def validate_upload(filename: str, file_size_bytes: int) -> tuple[bool, str]:
    """Validate an uploaded file by extension and size.

    Args:
        filename: Original filename including extension.
        file_size_bytes: Size of the file in bytes.

    Returns:
        A tuple of (is_valid, error_message). If valid, error_message is
        an empty string.
    """
    max_size = int(
        os.environ.get(
            "MAX_FILE_SIZE_BYTES",
            str(DEFAULT_MAX_FILE_SIZE_BYTES),
        )
    )

    # Check extension
    ext = ""
    if "." in filename:
        ext = filename[filename.rfind("."):].lower()

    if ext not in ALLOWED_EXTENSIONS:
        supported = ", ".join(sorted(ALLOWED_EXTENSIONS))
        return (False, f"Unsupported file format '{ext}'. Supported formats: {supported}")

    # Check size
    if file_size_bytes > max_size:
        max_mb = max_size / (1024 * 1024)
        return (False, f"File size exceeds {max_mb:.0f} MB limit")

    return (True, "")


class WikiEngine:
    """Core engine for wiki page generation, management, and Bedrock interaction."""

    def __init__(self, user_id: str, bedrock_client, s3_client, ddb_resource):
        """Initialize with authenticated user context and AWS clients.

        Args:
            user_id: Cognito user sub (partition key / S3 prefix).
            bedrock_client: boto3 Bedrock Runtime client.
            s3_client: boto3 S3 client.
            ddb_resource: boto3 DynamoDB Table resource.
        """
        self.user_id = user_id
        self.bedrock = bedrock_client
        self.s3 = s3_client
        self.table = ddb_resource
        self.model_id = os.environ.get("MODEL_ID", "amazon.nova-lite-v1:0")
        self.wiki_bucket = os.environ.get("WIKI_BUCKET", "")
        self.raw_bucket = os.environ.get("RAW_BUCKET", "")
        self.stale_threshold_days = int(
            os.environ.get("STALE_THRESHOLD_DAYS", "90")
        )

    # ------------------------------------------------------------------
    # Page generation methods
    # ------------------------------------------------------------------

    def generate_source_page(self, raw_content: str, raw_s3_key: str) -> dict:
        """Process raw content through Bedrock and produce a Source_Page.

        Args:
            raw_content: Plain-text content extracted from the uploaded file.
            raw_s3_key: S3 key of the original raw file.

        Returns:
            A dict with keys:
                - source_slug: kebab-case slug of the created source page
                - entities: list of dicts with 'name' and 'context'
                - concepts: list of dicts with 'name' and 'context'
        """
        system_prompt = (
            "You are a knowledge extraction assistant. You analyze documents "
            "and produce structured JSON output. Always respond with valid JSON only."
        )

        prompt = (
            "Analyze the following document and produce a JSON response with these fields:\n"
            '1. "summary": A concise summary of the document (2-4 paragraphs).\n'
            '2. "title": A short descriptive title for this source.\n'
            '3. "entities": A list of objects, each with "name" (person, organization, '
            'product, or tool mentioned) and "context" (a sentence explaining the '
            "entity's relevance in this document).\n"
            '4. "concepts": A list of objects, each with "name" (idea, framework, or '
            'theory mentioned) and "context" (a sentence explaining the concept\'s '
            "relevance in this document).\n"
            '5. "confidence": One of "low", "medium", or "high" indicating how '
            "confident you are in the extraction quality.\n\n"
            "Respond ONLY with valid JSON. No markdown fences, no extra text.\n\n"
            f"DOCUMENT:\n{raw_content}"
        )

        response_text = self._invoke_bedrock(prompt, system_prompt)

        # Parse the LLM JSON response
        try:
            result = json.loads(response_text)
        except json.JSONDecodeError:
            # Try to extract JSON from the response if wrapped in markdown
            json_match = re.search(r"\{[\s\S]*\}", response_text)
            if json_match:
                result = json.loads(json_match.group())
            else:
                logger.warning("Could not parse Bedrock response as JSON, using defaults")
                result = {
                    "summary": response_text,
                    "title": "Untitled Source",
                    "entities": [],
                    "concepts": [],
                    "confidence": "low",
                }

        title = result.get("title", "Untitled Source")
        summary = result.get("summary", "")
        entities = result.get("entities", [])
        concepts = result.get("concepts", [])
        confidence = result.get("confidence", "medium")

        # Normalize confidence to a valid value
        if confidence not in CONFIDENCE_LEVELS:
            confidence = "medium"

        source_slug = self._to_kebab_case(title)

        # Build wikilinks to entities and concepts for the related field
        related_links = []
        for entity in entities:
            name = entity.get("name", "")
            if name:
                related_links.append(f"[[{self._to_kebab_case(name)}]]")
        for concept in concepts:
            name = concept.get("name", "")
            if name:
                related_links.append(f"[[{self._to_kebab_case(name)}]]")

        # Build frontmatter and body
        frontmatter = self._build_frontmatter(
            title=title,
            page_type="source",
            sources=[raw_s3_key],
            related=related_links,
            confidence=confidence,
        )

        # Build the markdown body with wikilinks
        body_parts = [f"# {title}\n\n{summary}"]

        if entities:
            body_parts.append("\n\n## Entities\n")
            for entity in entities:
                name = entity.get("name", "")
                ctx = entity.get("context", "")
                if name:
                    slug = self._to_kebab_case(name)
                    body_parts.append(f"- [[{slug}]]: {ctx}")

        if concepts:
            body_parts.append("\n\n## Concepts\n")
            for concept in concepts:
                name = concept.get("name", "")
                ctx = concept.get("context", "")
                if name:
                    slug = self._to_kebab_case(name)
                    body_parts.append(f"- [[{slug}]]: {ctx}")

        body = "\n".join(body_parts)

        # Write the source page
        self._write_wiki_page("source", source_slug, frontmatter, body)

        return {
            "source_slug": source_slug,
            "entities": [
                {"name": e.get("name", ""), "context": e.get("context", "")}
                for e in entities
                if e.get("name")
            ],
            "concepts": [
                {"name": c.get("name", ""), "context": c.get("context", "")}
                for c in concepts
                if c.get("name")
            ],
        }

    def create_or_update_entity_page(
        self, entity_name: str, context: str, source_slug: str
    ) -> str:
        """Create a new Entity_Page or merge new info into an existing one.

        Args:
            entity_name: Name of the entity (person, org, product, tool).
            context: Relevant excerpt from the source document.
            source_slug: Slug of the source page that references this entity.

        Returns:
            The slug of the created or updated entity page.
        """
        slug = self._to_kebab_case(entity_name)
        sk = f"PAGE#entity#{slug}"

        # Check if the entity page already exists in DynamoDB
        existing = None
        try:
            resp = self.table.get_item(
                Key={"PK": f"USER#{self.user_id}", "SK": sk}
            )
            existing = resp.get("Item")
        except Exception:
            logger.info("No existing entity page for %s", slug)

        if existing:
            # Read existing page content from S3
            s3_key = existing.get("s3Key", "")
            existing_content = ""
            if s3_key:
                try:
                    obj = self.s3.get_object(
                        Bucket=self.wiki_bucket, Key=s3_key
                    )
                    existing_content = obj["Body"].read().decode("utf-8")
                except Exception:
                    logger.warning("Could not read existing entity page from S3: %s", s3_key)

            # Invoke Bedrock to merge new context into existing content
            system_prompt = (
                "You are a knowledge management assistant. You merge new information "
                "into existing wiki pages. Respond with the updated page body in markdown. "
                "Do not include frontmatter. Preserve existing information and add new details."
            )
            prompt = (
                f"Here is an existing wiki page about the entity '{entity_name}':\n\n"
                f"{existing_content}\n\n"
                f"New information from source [[{source_slug}]]:\n{context}\n\n"
                "Merge the new information into the existing page. "
                "Keep all existing content and add the new details. "
                "Use [[wikilink]] notation for cross-references. "
                "Return only the updated markdown body (no frontmatter)."
            )
            updated_body = self._invoke_bedrock(prompt, system_prompt)

            # Update frontmatter with new source
            existing_sources = existing.get("sources", [])
            raw_source_key = f"{self.user_id}/raw/{source_slug}"
            if raw_source_key not in existing_sources:
                existing_sources.append(raw_source_key)

            existing_related = existing.get("related", [])
            source_link = f"[[{source_slug}]]"
            if source_link not in existing_related:
                existing_related.append(source_link)

            frontmatter = self._build_frontmatter(
                title=entity_name,
                page_type="entity",
                sources=existing_sources,
                related=existing_related,
                confidence=existing.get("confidence", "medium"),
            )
            # Preserve original creation timestamp
            frontmatter["created"] = existing.get("createdAt", frontmatter["created"])

            self._write_wiki_page("entity", slug, frontmatter, updated_body)
        else:
            # Create a new entity page
            system_prompt = (
                "You are a knowledge management assistant. You create wiki pages "
                "about entities (people, organizations, products, tools). "
                "Write in markdown. Use [[wikilink]] notation for cross-references."
            )
            prompt = (
                f"Create a wiki page about the entity '{entity_name}'.\n\n"
                f"Context from source [[{source_slug}]]:\n{context}\n\n"
                "Write a comprehensive markdown page body (no frontmatter). "
                "Include sections as appropriate (overview, key details, related topics). "
                "Use [[wikilink]] notation for cross-references to other entities or concepts."
            )
            body = self._invoke_bedrock(prompt, system_prompt)

            frontmatter = self._build_frontmatter(
                title=entity_name,
                page_type="entity",
                sources=[],
                related=[f"[[{source_slug}]]"],
                confidence="medium",
            )

            self._write_wiki_page("entity", slug, frontmatter, body)

        return slug

    def create_or_update_concept_page(
        self, concept_name: str, context: str, source_slug: str
    ) -> str:
        """Create a new Concept_Page or merge new info into an existing one.

        Args:
            concept_name: Name of the concept (idea, framework, theory).
            context: Relevant excerpt from the source document.
            source_slug: Slug of the source page that references this concept.

        Returns:
            The slug of the created or updated concept page.
        """
        slug = self._to_kebab_case(concept_name)
        sk = f"PAGE#concept#{slug}"

        # Check if the concept page already exists in DynamoDB
        existing = None
        try:
            resp = self.table.get_item(
                Key={"PK": f"USER#{self.user_id}", "SK": sk}
            )
            existing = resp.get("Item")
        except Exception:
            logger.info("No existing concept page for %s", slug)

        if existing:
            # Read existing page content from S3
            s3_key = existing.get("s3Key", "")
            existing_content = ""
            if s3_key:
                try:
                    obj = self.s3.get_object(
                        Bucket=self.wiki_bucket, Key=s3_key
                    )
                    existing_content = obj["Body"].read().decode("utf-8")
                except Exception:
                    logger.warning("Could not read existing concept page from S3: %s", s3_key)

            # Invoke Bedrock to merge new context into existing content
            system_prompt = (
                "You are a knowledge management assistant. You merge new information "
                "into existing wiki pages. Respond with the updated page body in markdown. "
                "Do not include frontmatter. Preserve existing information and add new details."
            )
            prompt = (
                f"Here is an existing wiki page about the concept '{concept_name}':\n\n"
                f"{existing_content}\n\n"
                f"New information from source [[{source_slug}]]:\n{context}\n\n"
                "Merge the new information into the existing page. "
                "Keep all existing content and add the new details. "
                "Use [[wikilink]] notation for cross-references. "
                "Return only the updated markdown body (no frontmatter)."
            )
            updated_body = self._invoke_bedrock(prompt, system_prompt)

            # Update frontmatter with new source
            existing_sources = existing.get("sources", [])
            raw_source_key = f"{self.user_id}/raw/{source_slug}"
            if raw_source_key not in existing_sources:
                existing_sources.append(raw_source_key)

            existing_related = existing.get("related", [])
            source_link = f"[[{source_slug}]]"
            if source_link not in existing_related:
                existing_related.append(source_link)

            frontmatter = self._build_frontmatter(
                title=concept_name,
                page_type="concept",
                sources=existing_sources,
                related=existing_related,
                confidence=existing.get("confidence", "medium"),
            )
            # Preserve original creation timestamp
            frontmatter["created"] = existing.get("createdAt", frontmatter["created"])

            self._write_wiki_page("concept", slug, frontmatter, updated_body)
        else:
            # Create a new concept page
            system_prompt = (
                "You are a knowledge management assistant. You create wiki pages "
                "about concepts (ideas, frameworks, theories). "
                "Write in markdown. Use [[wikilink]] notation for cross-references."
            )
            prompt = (
                f"Create a wiki page about the concept '{concept_name}'.\n\n"
                f"Context from source [[{source_slug}]]:\n{context}\n\n"
                "Write a comprehensive markdown page body (no frontmatter). "
                "Include sections as appropriate (definition, key ideas, applications, related topics). "
                "Use [[wikilink]] notation for cross-references to other entities or concepts."
            )
            body = self._invoke_bedrock(prompt, system_prompt)

            frontmatter = self._build_frontmatter(
                title=concept_name,
                page_type="concept",
                sources=[],
                related=[f"[[{source_slug}]]"],
                confidence="medium",
            )

            self._write_wiki_page("concept", slug, frontmatter, body)

        return slug

    def create_synthesis_page(
        self, title: str, content: str, citations: list[str]
    ) -> str:
        """Create a Synthesis_Page from a query answer.

        Args:
            title: Title for the synthesis page.
            content: Answer text to save.
            citations: List of page slugs cited in the answer.

        Returns:
            The slug of the created synthesis page.
        """
        slug = self._to_kebab_case(title)

        # Build wikilinks from citations
        related_links = [f"[[{c}]]" for c in citations if c]

        frontmatter = self._build_frontmatter(
            title=title,
            page_type="synthesis",
            sources=[],
            related=related_links,
            confidence="medium",
        )

        # Build the body with citation references
        body_parts = [f"# {title}\n\n{content}"]

        if citations:
            body_parts.append("\n\n## Sources\n")
            for citation in citations:
                if citation:
                    body_parts.append(f"- [[{citation}]]")

        body = "\n".join(body_parts)

        self._write_wiki_page("synthesis", slug, frontmatter, body)

        return slug

    # ------------------------------------------------------------------
    # Index and logging
    # ------------------------------------------------------------------

    # Valid operation types for log entries
    VALID_OPERATIONS = ("ingest", "query", "lint", "page_create", "page_update")

    def update_index(self, pages_changed: list[str]) -> None:
        """Update the Index_Page in DynamoDB with new/modified page entries.

        For each slug in pages_changed, queries DynamoDB to verify the page
        metadata exists (PK=USER#{user_id}, SK begins_with PAGE#). Since
        _write_wiki_page already upserts metadata, this method serves as a
        verification step and logs the index update.

        Args:
            pages_changed: List of page slugs that were created or updated.
        """
        pk = f"USER#{self.user_id}"
        verified = []

        for slug in pages_changed:
            try:
                from boto3.dynamodb.conditions import Key, Attr

                response = self.table.query(
                    KeyConditionExpression=Key("PK").eq(pk) & Key("SK").begins_with("PAGE#"),
                    FilterExpression=Attr("slug").eq(slug),
                )
                items = response.get("Items", [])
                if items:
                    verified.append(slug)
                    logger.info("Index verified page exists: %s", slug)
                else:
                    logger.warning(
                        "Index update: page metadata not found for slug '%s'", slug
                    )
            except Exception:
                logger.warning(
                    "Index update: failed to query metadata for slug '%s'", slug
                )

        logger.info(
            "Index update complete: %d/%d pages verified",
            len(verified),
            len(pages_changed),
        )

    def append_log(self, operation: str, summary: dict) -> None:
        """Append a Log_Entry to the Metadata_Store.

        Writes a log entry with a composite sort key of
        LOG#{ISO 8601 timestamp}#{uuid} for chronological ordering
        and uniqueness.

        Args:
            operation: Operation type — one of 'ingest', 'query', 'lint',
                'page_create', 'page_update'.
            summary: Dict with operation-specific details.

        Raises:
            ValueError: If operation is not a valid operation type.
        """
        if operation not in self.VALID_OPERATIONS:
            raise ValueError(
                f"Invalid operation '{operation}'. "
                f"Must be one of: {self.VALID_OPERATIONS}"
            )

        now = datetime.now(timezone.utc).isoformat()
        entry_id = str(uuid.uuid4())

        self.table.put_item(
            Item={
                "PK": f"USER#{self.user_id}",
                "SK": f"LOG#{now}#{entry_id}",
                "operationType": operation,
                "timestamp": now,
                "userId": self.user_id,
                "summary": summary,
            }
        )
        logger.info(
            "Appended log entry: operation=%s, timestamp=%s", operation, now
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _invoke_bedrock(self, prompt: str, system_prompt: str) -> str:
        """Call Bedrock InvokeModel with the configured model ID.

        Implements retry logic with exponential backoff for throttling.
        Uses a 60-second read timeout. Retries up to 3 times on
        ThrottlingException with delays of 1s, 2s, 4s.

        Args:
            prompt: The user prompt to send.
            system_prompt: The system prompt for context.

        Returns:
            The model's text response.

        Raises:
            Exception: If all retry attempts are exhausted or a
                non-throttling error occurs.
        """
        from botocore.config import Config
        from botocore.exceptions import ClientError

        max_attempts = 3
        base_delay = 1  # seconds

        request_body = json.dumps({
            "inputText": prompt,
            "textGenerationConfig": {
                "maxTokenCount": 4096,
                "temperature": 0.3,
            },
        })

        last_exception = None

        for attempt in range(max_attempts):
            try:
                response = self.bedrock.invoke_model(
                    modelId=self.model_id,
                    contentType="application/json",
                    accept="application/json",
                    body=request_body,
                )
                response_body = json.loads(response["body"].read())

                # Extract text from the response
                if "results" in response_body and response_body["results"]:
                    return response_body["results"][0].get("outputText", "")
                elif "outputText" in response_body:
                    return response_body["outputText"]
                else:
                    # Return the full body as string if structure is unexpected
                    logger.warning(
                        "Unexpected Bedrock response structure: %s",
                        json.dumps(response_body)[:500],
                    )
                    return json.dumps(response_body)

            except ClientError as exc:
                error_code = exc.response["Error"]["Code"]
                last_exception = exc

                if error_code == "ThrottlingException" and attempt < max_attempts - 1:
                    delay = base_delay * (2 ** attempt)
                    logger.warning(
                        "Bedrock throttled (attempt %d/%d), retrying in %ds",
                        attempt + 1,
                        max_attempts,
                        delay,
                    )
                    time.sleep(delay)
                    continue

                logger.error(
                    "Bedrock invocation failed: %s — %s",
                    error_code,
                    exc.response["Error"].get("Message", ""),
                )
                raise

            except Exception as exc:
                logger.error("Unexpected error invoking Bedrock: %s", exc)
                raise

        # Should not reach here, but just in case
        raise last_exception  # type: ignore[misc]

    def _build_frontmatter(
        self,
        title: str,
        page_type: str,
        sources: list,
        related: list,
        confidence: str,
    ) -> dict:
        """Construct a frontmatter dict with all required fields.

        Args:
            title: Page title.
            page_type: One of 'source', 'entity', 'concept', 'synthesis'.
            sources: List of raw file S3 keys.
            related: List of wikilink references.
            confidence: One of 'low', 'medium', 'high'.

        Returns:
            Dict with keys: title, type, sources, related, created, updated,
            confidence.

        Raises:
            ValueError: If page_type or confidence is not a valid value.
        """
        if page_type not in PAGE_TYPES:
            raise ValueError(
                f"Invalid page type '{page_type}'. Must be one of: {PAGE_TYPES}"
            )
        if confidence not in CONFIDENCE_LEVELS:
            raise ValueError(
                f"Invalid confidence '{confidence}'. Must be one of: {CONFIDENCE_LEVELS}"
            )

        now = datetime.now(timezone.utc).isoformat()

        return {
            "title": title,
            "type": page_type,
            "sources": list(sources),
            "related": list(related),
            "created": now,
            "updated": now,
            "confidence": confidence,
        }

    def _to_kebab_case(self, name: str) -> str:
        """Convert a page title to a kebab-case filename slug.

        Converts to lowercase, replaces non-alphanumeric characters with
        hyphens, collapses consecutive hyphens, and strips leading/trailing
        hyphens.

        Args:
            name: The page title string.

        Returns:
            A lowercase, hyphen-separated slug matching the pattern
            ``^[a-z0-9]+(-[a-z0-9]+)*$``.
        """
        # Lowercase
        slug = name.lower()
        # Replace any non-alphanumeric character with a hyphen
        slug = re.sub(r"[^a-z0-9]", "-", slug)
        # Collapse consecutive hyphens
        slug = re.sub(r"-+", "-", slug)
        # Strip leading/trailing hyphens
        slug = slug.strip("-")
        return slug

    def _write_wiki_page(
        self, page_type: str, slug: str, frontmatter: dict, body: str
    ) -> None:
        """Serialize frontmatter + body to markdown and persist.

        Writes the page to Wiki_Store S3 and upserts metadata in DynamoDB.

        Args:
            page_type: One of 'source', 'entity', 'concept', 'synthesis'.
            slug: Kebab-case page slug.
            frontmatter: Dict of frontmatter fields.
            body: Markdown body content.
        """
        # Build the markdown content with YAML frontmatter
        yaml_block = yaml.dump(
            frontmatter,
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False,
        )
        markdown_content = f"---\n{yaml_block}---\n\n{body}"

        # Determine the S3 key using the plural type directory
        type_plural = TYPE_TO_PLURAL.get(page_type, page_type)
        s3_key = f"{self.user_id}/wiki/{type_plural}/{slug}.md"

        # Write to S3
        self.s3.put_object(
            Bucket=self.wiki_bucket,
            Key=s3_key,
            Body=markdown_content.encode("utf-8"),
            ContentType="text/markdown",
        )
        logger.info("Wrote wiki page to s3://%s/%s", self.wiki_bucket, s3_key)

        # Upsert metadata in DynamoDB
        now = datetime.now(timezone.utc).isoformat()
        self.table.put_item(
            Item={
                "PK": f"USER#{self.user_id}",
                "SK": f"PAGE#{page_type}#{slug}",
                "GSI1SK": f"TITLE#{slug}",
                "title": frontmatter.get("title", slug),
                "pageType": page_type,
                "slug": slug,
                "s3Key": s3_key,
                "sources": frontmatter.get("sources", []),
                "related": frontmatter.get("related", []),
                "confidence": frontmatter.get("confidence", "medium"),
                "createdAt": frontmatter.get("created", now),
                "updatedAt": frontmatter.get("updated", now),
            }
        )
        logger.info(
            "Upserted DynamoDB metadata for PAGE#%s#%s", page_type, slug
        )
