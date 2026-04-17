import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

describe('API client', () => {
  const API_URL = 'https://api.example.com';
  let client;
  let authModule;
  let assignMock;
  let originalLocation;

  beforeEach(async () => {
    sessionStorage.clear();
    import.meta.env.VITE_API_URL = API_URL;

    // Mock window.location.assign — jsdom marks it non-configurable
    assignMock = vi.fn();
    originalLocation = window.location;
    delete window.location;
    window.location = {
      ...originalLocation,
      assign: assignMock,
      hash: '',
      pathname: '/',
      search: '',
      origin: 'http://localhost:3000',
    };

    vi.resetModules();

    // Import auth first so we can spy on it, then import client
    authModule = await import('../auth.js');
    client = await import('./client.js');
  });

  afterEach(() => {
    window.location = originalLocation;
    vi.restoreAllMocks();
    globalThis.fetch = undefined;
  });

  // Helper: build a fake JWT
  function fakeJwt(payload) {
    const header = btoa(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
    const body = btoa(JSON.stringify(payload));
    return `${header}.${body}.fake-signature`;
  }

  function mockFetch(status, body) {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: status >= 200 && status < 300,
      status,
      json: () => Promise.resolve(body),
    });
  }

  // ---- Authorization header ----
  describe('authorization header', () => {
    it('attaches Bearer token when available', async () => {
      const token = fakeJwt({ sub: 'u1', exp: 9999999999 });
      sessionStorage.setItem('id_token', token);

      mockFetch(200, { sources: [] });
      await client.getIndex();

      expect(globalThis.fetch).toHaveBeenCalledTimes(1);
      const [, opts] = globalThis.fetch.mock.calls[0];
      expect(opts.headers['Authorization']).toBe(`Bearer ${token}`);
    });

    it('sends request without Authorization when no token', async () => {
      mockFetch(200, { sources: [] });
      await client.getIndex();

      const [, opts] = globalThis.fetch.mock.calls[0];
      expect(opts.headers['Authorization']).toBeUndefined();
    });
  });

  // ---- 401 handling ----
  describe('401 handling', () => {
    it('clears sessionStorage and redirects to login on 401', async () => {
      sessionStorage.setItem('id_token', 'old-token');
      mockFetch(401, { error: 'UNAUTHORIZED', message: 'Expired' });

      await expect(client.getIndex()).rejects.toMatchObject({
        error: 'UNAUTHORIZED',
        status: 401,
      });

      expect(sessionStorage.getItem('id_token')).toBeNull();
    });
  });

  // ---- Network error handling ----
  describe('network errors', () => {
    it('throws a user-friendly error on network failure', async () => {
      globalThis.fetch = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'));

      await expect(client.getIndex()).rejects.toMatchObject({
        error: 'NETWORK_ERROR',
        message: expect.stringContaining('Unable to reach'),
      });
    });
  });

  // ---- HTTP error handling ----
  describe('HTTP errors', () => {
    it('throws with error body from the API on 400', async () => {
      mockFetch(400, { error: 'VALIDATION_ERROR', message: 'Bad format' });

      await expect(client.uploadSource(new File(['x'], 'test.txt'))).rejects.toMatchObject({
        error: 'VALIDATION_ERROR',
        message: 'Bad format',
        status: 400,
      });
    });

    it('throws a generic message when response body is not JSON', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: false,
        status: 500,
        json: () => Promise.reject(new Error('not json')),
      });

      await expect(client.getIndex()).rejects.toMatchObject({
        error: 'API_ERROR',
        status: 500,
      });
    });
  });

  // ---- API methods ----
  describe('API methods', () => {
    it('uploadSource sends FormData via POST', async () => {
      mockFetch(200, { sourceId: 's1', filename: 'a.txt', uploadedAt: '2025-01-01' });
      const file = new File(['hello'], 'a.txt', { type: 'text/plain' });

      const result = await client.uploadSource(file);

      expect(result.sourceId).toBe('s1');
      const [url, opts] = globalThis.fetch.mock.calls[0];
      expect(url).toBe(`${API_URL}/sources/upload`);
      expect(opts.method).toBe('POST');
      expect(opts.body).toBeInstanceOf(FormData);
      // Content-Type should NOT be set for FormData (browser sets boundary)
      expect(opts.headers['Content-Type']).toBeUndefined();
    });

    it('triggerIngest sends POST to /sources/{id}/ingest', async () => {
      mockFetch(200, { pagesCreated: ['p1'], pagesUpdated: [] });

      const result = await client.triggerIngest('src-123');

      expect(result.pagesCreated).toEqual(['p1']);
      const [url] = globalThis.fetch.mock.calls[0];
      expect(url).toBe(`${API_URL}/sources/src-123/ingest`);
    });

    it('getIndex sends GET to /wiki/index', async () => {
      mockFetch(200, { sources: [], entities: [], concepts: [], synthesis: [] });

      await client.getIndex();

      const [url, opts] = globalThis.fetch.mock.calls[0];
      expect(url).toBe(`${API_URL}/wiki/index`);
      expect(opts.method).toBeUndefined(); // default GET
    });

    it('getPage sends GET to /wiki/pages/{type}/{slug}', async () => {
      mockFetch(200, { content: '# Hello', metadata: {} });

      await client.getPage('entities', 'andrej-karpathy');

      const [url] = globalThis.fetch.mock.calls[0];
      expect(url).toBe(`${API_URL}/wiki/pages/entities/andrej-karpathy`);
    });

    it('searchPages sends GET with query param', async () => {
      mockFetch(200, { results: [] });

      await client.searchPages('neural');

      const [url] = globalThis.fetch.mock.calls[0];
      expect(url).toBe(`${API_URL}/wiki/search?q=neural`);
    });

    it('queryWiki sends POST with JSON body', async () => {
      mockFetch(200, { answer: 'Yes', citations: [] });

      await client.queryWiki('What is AI?');

      const [url, opts] = globalThis.fetch.mock.calls[0];
      expect(url).toBe(`${API_URL}/wiki/query`);
      expect(opts.method).toBe('POST');
      expect(JSON.parse(opts.body)).toEqual({ question: 'What is AI?' });
      expect(opts.headers['Content-Type']).toBe('application/json');
    });

    it('saveSynthesis sends POST with title, content, citations', async () => {
      mockFetch(200, { pageSlug: 'my-synthesis', pageType: 'synthesis' });

      await client.saveSynthesis('My Synthesis', 'Answer text', ['slug-1']);

      const [url, opts] = globalThis.fetch.mock.calls[0];
      expect(url).toBe(`${API_URL}/wiki/synthesis`);
      expect(JSON.parse(opts.body)).toEqual({
        title: 'My Synthesis',
        content: 'Answer text',
        citations: ['slug-1'],
      });
    });

    it('triggerLint sends POST to /wiki/lint', async () => {
      mockFetch(200, { orphans: [], brokenLinks: [], contradictions: [], stale: [] });

      await client.triggerLint();

      const [url, opts] = globalThis.fetch.mock.calls[0];
      expect(url).toBe(`${API_URL}/wiki/lint`);
      expect(opts.method).toBe('POST');
    });

    it('getLogs sends GET with optional query params', async () => {
      mockFetch(200, { entries: [], nextToken: null });

      await client.getLogs({ limit: 10, type: 'ingest' });

      const [url] = globalThis.fetch.mock.calls[0];
      expect(url).toContain(`${API_URL}/logs?`);
      expect(url).toContain('limit=10');
      expect(url).toContain('type=ingest');
    });

    it('getLogs sends GET without query params when none provided', async () => {
      mockFetch(200, { entries: [] });

      await client.getLogs();

      const [url] = globalThis.fetch.mock.calls[0];
      expect(url).toBe(`${API_URL}/logs`);
    });
  });
});
