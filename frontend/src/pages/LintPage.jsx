import { useState } from 'react';
import { triggerLint } from '../api/client';
import LintTrigger from '../components/lint/LintTrigger';
import LintReport from '../components/lint/LintReport';

/**
 * Composes LintTrigger and LintReport.
 */
export default function LintPage() {
  const [loading, setLoading] = useState(false);
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);

  async function handleLint() {
    setLoading(true);
    setError(null);
    setReport(null);

    try {
      const data = await triggerLint();
      setReport(data);
    } catch (err) {
      setError(err.message || 'Lint check failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="p-6 max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Wiki Health Check</h1>
        <p className="text-sm text-gray-500 mt-1">
          Scan your wiki for orphan pages, broken links, contradictions, and stale content.
        </p>
      </div>

      <LintTrigger loading={loading} onTrigger={handleLint} />

      {error && (
        <p className="text-sm text-red-600" role="alert">{error}</p>
      )}

      <LintReport report={report} />
    </div>
  );
}
