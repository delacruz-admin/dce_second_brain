import { useState } from 'react';
import { queryWiki } from '../api/client';
import QueryInput from '../components/query/QueryInput';
import QueryResult from '../components/query/QueryResult';
import SaveSynthesis from '../components/query/SaveSynthesis';

/**
 * Composes QueryInput, QueryResult, and SaveSynthesis into a query workflow page.
 */
export default function QueryPage() {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  async function handleQuery(question) {
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const data = await queryWiki(question);
      setResult(data);
    } catch (err) {
      setError(err.message || 'Query failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="p-6 max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Query Wiki</h1>
        <p className="text-sm text-gray-500 mt-1">
          Ask a natural language question about your knowledge base.
        </p>
      </div>

      <QueryInput onSubmit={handleQuery} loading={loading} />

      {error && (
        <p className="text-sm text-red-600" role="alert">{error}</p>
      )}

      <QueryResult result={result} />

      {result && (
        <SaveSynthesis
          answer={result.answer}
          citations={result.citations}
          disabled={loading}
        />
      )}
    </div>
  );
}
