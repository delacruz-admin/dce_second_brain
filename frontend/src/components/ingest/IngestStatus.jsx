import { useState } from 'react';
import { triggerIngest } from '../../api/client';

/**
 * Shows upload confirmation and provides a button to trigger ingestion.
 *
 * @param {{ uploadResult: { sourceId: string, filename: string, uploadedAt: string } | null }} props
 */
export default function IngestStatus({ uploadResult }) {
  const [ingesting, setIngesting] = useState(false);
  const [ingestResult, setIngestResult] = useState(null);
  const [error, setError] = useState(null);

  async function handleIngest() {
    if (!uploadResult?.sourceId) return;

    setIngesting(true);
    setError(null);
    setIngestResult(null);

    try {
      const result = await triggerIngest(uploadResult.sourceId);
      setIngestResult(result);
    } catch (err) {
      setError(err.message || 'Ingestion failed');
    } finally {
      setIngesting(false);
    }
  }

  if (!uploadResult) return null;

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-4">
      {/* Upload confirmation */}
      <div className="space-y-1">
        <h3 className="text-sm font-semibold text-gray-900">Upload Complete</h3>
        <p className="text-sm text-gray-600">
          <span className="font-medium">{uploadResult.filename}</span>
          {' '}uploaded at{' '}
          {new Date(uploadResult.uploadedAt).toLocaleString()}
        </p>
      </div>

      {/* Ingest trigger */}
      {!ingestResult && (
        <button
          onClick={handleIngest}
          disabled={ingesting}
          className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        >
          {ingesting ? 'Processing…' : 'Generate Wiki Pages'}
        </button>
      )}

      {/* Error */}
      {error && (
        <p className="text-sm text-red-600" role="alert">{error}</p>
      )}

      {/* Ingest results */}
      {ingestResult && (
        <div className="space-y-2">
          <h4 className="text-sm font-semibold text-green-700">Ingestion Complete</h4>

          {ingestResult.pagesCreated?.length > 0 && (
            <div>
              <p className="text-xs text-gray-500 uppercase tracking-wider">Pages Created</p>
              <ul className="mt-1 space-y-0.5">
                {ingestResult.pagesCreated.map((page, i) => (
                  <li key={i} className="text-sm text-gray-700">• {page}</li>
                ))}
              </ul>
            </div>
          )}

          {ingestResult.pagesUpdated?.length > 0 && (
            <div>
              <p className="text-xs text-gray-500 uppercase tracking-wider">Pages Updated</p>
              <ul className="mt-1 space-y-0.5">
                {ingestResult.pagesUpdated.map((page, i) => (
                  <li key={i} className="text-sm text-gray-700">• {page}</li>
                ))}
              </ul>
            </div>
          )}

          {(!ingestResult.pagesCreated?.length && !ingestResult.pagesUpdated?.length) && (
            <p className="text-sm text-gray-500">No pages were created or updated.</p>
          )}
        </div>
      )}
    </div>
  );
}
