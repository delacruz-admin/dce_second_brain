import ActivityLog from '../components/logs/ActivityLog';

/**
 * Wraps ActivityLog in a page layout.
 */
export default function LogsPage() {
  return (
    <div className="p-6 max-w-2xl mx-auto space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Activity Logs</h1>
        <p className="text-sm text-gray-500 mt-1">
          Recent operations on your knowledge base.
        </p>
      </div>

      <ActivityLog />
    </div>
  );
}
