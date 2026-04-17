import { useState } from 'react';

/**
 * Text area + submit button for natural language questions.
 *
 * @param {{ onSubmit: (question: string) => void, loading: boolean }} props
 */
export default function QueryInput({ onSubmit, loading }) {
  const [question, setQuestion] = useState('');

  function handleSubmit(e) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || loading) return;
    onSubmit(trimmed);
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <label htmlFor="query-input" className="block text-sm font-medium text-gray-700">
        Ask a question
      </label>
      <textarea
        id="query-input"
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder="What do you want to know about your knowledge base?"
        rows={3}
        className="w-full px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-y"
      />
      <button
        type="submit"
        disabled={!question.trim() || loading}
        className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
      >
        {loading ? 'Querying…' : 'Ask'}
      </button>
    </form>
  );
}
