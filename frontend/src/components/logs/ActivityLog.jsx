import { useEffect, useState } from 'react';
import { getLogs } from '../../api/client';

const OP_LABELS = {
  ingest: '📥 Ingest',
  query: '🔍 Query',
  lint: '🩺 Lint',
  page_create: '📄 Page Created',
  page_update: '✏️ Page Updated',
};

/**
 * Fetches log entries via the API, displays them in reverse chronological order,
 * and supports pagination (load more button).
 */
export default function ActivityLog() {
  const [entries, setEntries] = useState([]);
  const [nextToken, setNextToken] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState(null);

  async function fetchLogs(token) {
    try {
      const data = await getLogs({ limit: 20, nextToken: token });
      return data;
    } catch (err) {
      throw err;
    }
  }

  useEffect(() => {
    let cancelled = false;
    setLoading(true);

    fetchLogs(null)
      .then((data) => {
        if (!cancelled) {
          setEntries(data.entries || []);
          setNextToken(data.nextToken || null);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message || 'Failed to load logs');
          setLoading(false);
        }
      });

    return () => { cancelled = true; };
  }, []);

  async function handleLoadMore() {
    if (!nextToken || loadingMore) return;

    setLoadingMore(true);
    try {
      const data = await fetchLogs(nextToken);
      setEntries((prev) => [...prev, ...(data.entries || [])]);
      setNextToken(data.nextToken || null);
    } catch (err) {
      setError(err.message || 'Failed to load more logs');
    } finally {
      setLoadingMore(false);
    }
  }

  if (loading) {
    return <p className="text-sm text-gray-500 p-4">Loading logs…</p>;
  }

  if (error) {
    return <p className="text-sm text-red-600 p-4">{error}</p>;
  }

  if (entries.length === 0) {
    return <p className="text-sm text-gray-400 p-4 text-center">No activity yet.</p>;
  }

  return (
    <div className="space-y-3">
      <ul className="divide-y divide-gray-100">
        {entries.map((entry, i) => (
          <li key={entry.SK || i} className="py-3 flex items-start gap-3">
            <span className="text-sm flex-shrink-0">
              {OP_LABELS[entry.operationType] || entry.operationType}
            </span>
            <div className="flex-1 min-w-0">
              {entry.summary && typeof entry.summary === 'object' ? (
                <p className="text-sm text-gray-700 truncate">
                  {entry.summary.sourceFile && `File: ${entry.summary.sourceFile}`}
                  {entry.summary.pagesCreated?.length > 0 && ` — ${entry.summary.pagesCreated.length} created`}
                  {entry.summary.pagesUpdated?.length > 0 && ` — ${entry.summary.pagesUpdated.length} updated`}
                  {!entry.summary.sourceFile && JSON.stringify(entry.summary)}
                </p>
              ) : (
                <p className="text-sm text-gray-700">{String(entry.summary || '')}</p>
              )}
            </div>
            <time className="text-xs text-gray-400 flex-shrink-0">
              {entry.timestamp ? new Date(entry.timestamp).toLocaleString() : '—'}
            </time>
          </li>
        ))}
      </ul>

      {nextToken && (
        <div className="text-center pt-2">
          <button
            onClick={handleLoadMore}
            disabled={loadingMore}
            className="px-4 py-1.5 text-sm font-medium text-blue-600 border border-blue-300 rounded-md hover:bg-blue-50 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {loadingMore ? 'Loading…' : 'Load More'}
          </button>
        </div>
      )}
    </div>
  );
}
