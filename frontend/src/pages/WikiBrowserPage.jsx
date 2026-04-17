import { useParams } from 'react-router-dom';
import IndexPage from '../components/wiki/IndexPage';
import WikiPage from '../components/wiki/WikiPage';

/**
 * Split-pane layout: IndexPage + SearchBar on the left, WikiPage on the right.
 * Uses route params to determine which page to display.
 */
export default function WikiBrowserPage() {
  const { type, slug } = useParams();

  return (
    <div className="flex h-full">
      {/* Left pane — Index */}
      <div className="w-72 flex-shrink-0 border-r border-gray-200 bg-white overflow-hidden flex flex-col">
        <IndexPage />
      </div>

      {/* Right pane — Page viewer */}
      <div className="flex-1 overflow-auto bg-white">
        <WikiPage type={type} slug={slug} />
      </div>
    </div>
  );
}
