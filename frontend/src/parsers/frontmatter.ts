import yaml from 'js-yaml';

/**
 * Structured frontmatter for a wiki page.
 */
export interface WikiFrontmatter {
  title: string;
  type: 'source' | 'entity' | 'concept' | 'synthesis';
  sources: string[];
  related: string[];
  created: string;   // ISO 8601
  updated: string;   // ISO 8601
  confidence: 'low' | 'medium' | 'high';
}

/**
 * A parsed wiki page with separated frontmatter and body content.
 */
export interface ParsedWikiPage {
  frontmatter: WikiFrontmatter;
  body: string;
}

const DEFAULT_FRONTMATTER: WikiFrontmatter = {
  title: '',
  type: 'source',
  sources: [],
  related: [],
  created: '',
  updated: '',
  confidence: 'low',
};

/**
 * Parse a markdown string with YAML frontmatter delimited by '---'.
 * Returns the structured frontmatter and the remaining body content.
 *
 * Edge cases:
 * - Missing frontmatter: returns default frontmatter with the entire string as body
 * - Empty body: returns parsed frontmatter with empty string body
 * - Malformed YAML: returns default frontmatter with the entire string as body
 */
export function parseFrontmatter(markdown: string): ParsedWikiPage {
  if (!markdown || typeof markdown !== 'string') {
    return { frontmatter: { ...DEFAULT_FRONTMATTER }, body: '' };
  }

  const trimmed = markdown.trimStart();

  // Frontmatter must start with '---' on its own line
  if (!trimmed.startsWith('---')) {
    return { frontmatter: { ...DEFAULT_FRONTMATTER }, body: markdown };
  }

  // Find the closing '---' delimiter (skip the opening one)
  const afterOpening = trimmed.indexOf('\n');
  if (afterOpening === -1) {
    return { frontmatter: { ...DEFAULT_FRONTMATTER }, body: markdown };
  }

  const closingIndex = trimmed.indexOf('\n---', afterOpening);
  if (closingIndex === -1) {
    return { frontmatter: { ...DEFAULT_FRONTMATTER }, body: markdown };
  }

  const yamlContent = trimmed.slice(afterOpening + 1, closingIndex);
  // Body starts after the closing '---' and its newline
  const bodyStart = closingIndex + 4; // length of '\n---'
  const rawBody = trimmed.slice(bodyStart);
  // Strip exactly one leading newline from body if present
  const body = rawBody.startsWith('\n') ? rawBody.slice(1) : rawBody;

  try {
    const parsed = yaml.load(yamlContent);

    if (!parsed || typeof parsed !== 'object') {
      return { frontmatter: { ...DEFAULT_FRONTMATTER }, body: markdown };
    }

    const fm = parsed as Record<string, unknown>;

    const frontmatter: WikiFrontmatter = {
      title: typeof fm.title === 'string' ? fm.title : '',
      type: isValidType(fm.type) ? fm.type : 'source',
      sources: toStringArray(fm.sources),
      related: toStringArray(fm.related),
      created: typeof fm.created === 'string' ? fm.created : '',
      updated: typeof fm.updated === 'string' ? fm.updated : '',
      confidence: isValidConfidence(fm.confidence) ? fm.confidence : 'low',
    };

    return { frontmatter, body };
  } catch {
    // Malformed YAML — return default frontmatter with entire input as body
    return { frontmatter: { ...DEFAULT_FRONTMATTER }, body: markdown };
  }
}

/**
 * Serialize a ParsedWikiPage back into a markdown string with
 * '---' delimited YAML frontmatter followed by the body content.
 */
export function serializeFrontmatter(page: ParsedWikiPage): string {
  const fm = page.frontmatter;

  // Build a plain object for YAML serialization to control field order
  const obj: Record<string, unknown> = {
    title: fm.title,
    type: fm.type,
    sources: fm.sources,
    related: fm.related,
    created: fm.created,
    updated: fm.updated,
    confidence: fm.confidence,
  };

  const yamlStr = yaml.dump(obj, {
    lineWidth: -1,       // Don't wrap long lines
    quotingType: '"',    // Use double quotes for strings
    forceQuotes: false,  // Only quote when necessary
    sortKeys: false,     // Preserve field order
    noRefs: true,        // Don't use YAML anchors/aliases
  }).trimEnd();

  const body = page.body;
  if (body) {
    return `---\n${yamlStr}\n---\n${body}`;
  }
  return `---\n${yamlStr}\n---\n`;
}

// --- Helpers ---

function isValidType(value: unknown): value is WikiFrontmatter['type'] {
  return typeof value === 'string' && ['source', 'entity', 'concept', 'synthesis'].includes(value);
}

function isValidConfidence(value: unknown): value is WikiFrontmatter['confidence'] {
  return typeof value === 'string' && ['low', 'medium', 'high'].includes(value);
}

function toStringArray(value: unknown): string[] {
  if (Array.isArray(value)) {
    return value.filter((item): item is string => typeof item === 'string');
  }
  return [];
}
