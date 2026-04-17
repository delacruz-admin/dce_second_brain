/**
 * Button to start a lint scan via the API, showing a loading state during the scan.
 *
 * @param {{ onLintComplete: (report: object) => void, loading: boolean, onTrigger: () => void }} props
 */
export default function LintTrigger({ loading, onTrigger }) {
  return (
    <div className="flex items-center gap-3">
      <button
        onClick={onTrigger}
        disabled={loading}
        className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
      >
        {loading ? 'Scanning…' : 'Run Lint Check'}
      </button>
      {loading && (
        <span className="text-sm text-gray-500">
          Analyzing your wiki for issues…
        </span>
      )}
    </div>
  );
}
