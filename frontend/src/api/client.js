/**
 * API client for the Second Brain backend.
 *
 * Wraps fetch with:
 *   - Authorization: Bearer {token} header on every request
 *   - Automatic 401 handling (clear session, redirect to Cognito sign-in)
 *   - User-friendly error objects for network and server errors
 *
 * Reads the API base URL from: import.meta.env.VITE_API_URL
 */

import { getToken, login } from '../auth';

const API_BASE = import.meta.env.VITE_API_URL || '';

/**
 * @typedef {Object} ApiError
 * @property {string} error   – Machine-readable error code.
 * @property {string} message – Human-readable description.
 * @property {number} [status] – HTTP status code (absent for network errors).
 */

/**
 * Perform an authenticated fetch request.
 *
 * @param {string} path    – API path relative to the base URL (e.g. "/wiki/index").
 * @param {RequestInit} [options] – Standard fetch options (method, body, headers, etc.).
 * @returns {Promise<any>} Parsed JSON response body.
 * @throws {ApiError} On HTTP errors or network failures.
 */
async function request(path, options = {}) {
  const token = getToken();

  const headers = {
    ...options.headers,
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  // Only set Content-Type for JSON bodies; let the browser handle multipart
  if (options.body && !(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
  }

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });
  } catch (err) {
    throw {
      error: 'NETWORK_ERROR',
      message: 'Unable to reach the server. Please check your connection and try again.',
    };
  }

  // Handle 401 — session expired or invalid token
  if (response.status === 401) {
    sessionStorage.removeItem('id_token');
    login();
    throw {
      error: 'UNAUTHORIZED',
      message: 'Your session has expired. Redirecting to sign in…',
      status: 401,
    };
  }

  // Try to parse JSON body (API always returns JSON)
  let body;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  if (!response.ok) {
    throw {
      error: body?.error || 'API_ERROR',
      message: body?.message || `Request failed with status ${response.status}`,
      status: response.status,
    };
  }

  return body;
}

// ---------------------------------------------------------------------------
// API methods
// ---------------------------------------------------------------------------

/**
 * Upload a raw source file.
 * @param {File} file – The file to upload.
 * @returns {Promise<{ sourceId: string, filename: string, uploadedAt: string }>}
 */
export function uploadSource(file) {
  const formData = new FormData();
  formData.append('file', file);

  return request('/sources/upload', {
    method: 'POST',
    body: formData,
  });
}

/**
 * Trigger wiki generation for an uploaded source.
 * @param {string} sourceId – The ID returned from uploadSource.
 * @returns {Promise<{ pagesCreated: string[], pagesUpdated: string[] }>}
 */
export function triggerIngest(sourceId) {
  return request(`/sources/${encodeURIComponent(sourceId)}/ingest`, {
    method: 'POST',
  });
}

/**
 * Retrieve the master wiki index grouped by page type.
 * @returns {Promise<{ sources: any[], entities: any[], concepts: any[], synthesis: any[] }>}
 */
export function getIndex() {
  return request('/wiki/index');
}

/**
 * Retrieve a specific wiki page by type and slug.
 * @param {string} type – Page type (sources, entities, concepts, synthesis).
 * @param {string} slug – Page slug (kebab-case).
 * @returns {Promise<{ content: string, metadata: object }>}
 */
export function getPage(type, slug) {
  return request(`/wiki/pages/${encodeURIComponent(type)}/${encodeURIComponent(slug)}`);
}

/**
 * Search wiki pages by query string.
 * @param {string} query – Search query (title prefix / type filter).
 * @returns {Promise<{ results: Array<{ slug: string, title: string, type: string, confidence: string, updatedAt: string }> }>}
 */
export function searchPages(query) {
  return request(`/wiki/search?q=${encodeURIComponent(query)}`);
}

/**
 * Ask a natural language question against the wiki.
 * @param {string} question – The user's question.
 * @returns {Promise<{ answer: string, citations: Array<{ slug: string, title: string, type: string }> }>}
 */
export function queryWiki(question) {
  return request('/wiki/query', {
    method: 'POST',
    body: JSON.stringify({ question }),
  });
}

/**
 * Save a query answer as a Synthesis_Page.
 * @param {string} title    – Title for the synthesis page.
 * @param {string} content  – Answer text to save.
 * @param {string[]} citations – Slugs of cited wiki pages.
 * @returns {Promise<{ pageSlug: string, pageType: string }>}
 */
export function saveSynthesis(title, content, citations) {
  return request('/wiki/synthesis', {
    method: 'POST',
    body: JSON.stringify({ title, content, citations }),
  });
}

/**
 * Trigger a lint health check on the wiki.
 * @returns {Promise<{ orphans: any[], brokenLinks: any[], contradictions: any[], stale: any[] }>}
 */
export function triggerLint() {
  return request('/wiki/lint', {
    method: 'POST',
  });
}

/**
 * Retrieve operation log entries (paginated, reverse chronological).
 * @param {object} [params]
 * @param {number} [params.limit]     – Max entries to return.
 * @param {string} [params.nextToken] – Pagination token from a previous response.
 * @param {string} [params.type]      – Filter by operation type.
 * @returns {Promise<{ entries: any[], nextToken?: string }>}
 */
export function getLogs({ limit, nextToken, type } = {}) {
  const query = new URLSearchParams();
  if (limit != null) query.set('limit', String(limit));
  if (nextToken) query.set('nextToken', nextToken);
  if (type) query.set('type', type);

  const qs = query.toString();
  return request(`/logs${qs ? `?${qs}` : ''}`);
}
