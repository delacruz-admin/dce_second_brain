import { useState } from 'react';
import { saveSynthesis } from '../../api/client';

/**
 * Button to save the current query answer as a Synthesis_Page.
 *
 * @param {{ answer: string, citations: Array<{ slug: string }>, disabled: boolean }} props
 */
export default function SaveSynthesis({ answer, citations, disabled }) {
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(null);
  const [error, setError] = useState(null);
  const [title, setTitle] = useState('');

  async function handleSave() {
    if (!answer || saving) return;

    const pageTitle = title.trim() || 'Untitled Synthesis';
    const citationSlugs = (citations || []).map((c) => c.slug);

    setSaving(true);
    setError(null);

    try {
      const result = await saveSynthesis(pageTitle, answer, citationSlugs);
      setSaved(result);
    } catch (err) {
      setError(err.message || 'Failed to save synthesis');
    } finally {
      setSaving(false);
    }
  }

  if (saved) {
    return (
      <div className="bg-green-50 border border-green-200 rounded-lg p-3 text-sm text-green-700">
        Saved as <span className="font-medium">{saved.pageSlug}</span> ({saved.pageType})
      </div>
    );
  }

  return (
    <div className="flex items-end gap-2">
      <div className="flex-1">
        <label htmlFor="synthesis-title" className="block text-xs text-gray-500 mb-1">
          Page title (optional)
        </label>
        <input
          id="synthesis-title"
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Untitled Synthesis"
          className="w-full px-3 py-1.5 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>
      <button
        onClick={handleSave}
        disabled={disabled || saving || !answer}
        className="px-4 py-1.5 text-sm font-medium text-white bg-green-600 rounded-md hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors whitespace-nowrap"
      >
        {saving ? 'Saving…' : 'Save as Synthesis'}
      </button>
      {error && <p className="text-sm text-red-600">{error}</p>}
    </div>
  );
}
