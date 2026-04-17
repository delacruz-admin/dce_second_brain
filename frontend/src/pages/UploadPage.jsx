import { useState } from 'react';
import UploadForm from '../components/ingest/UploadForm';
import IngestStatus from '../components/ingest/IngestStatus';

/**
 * Composes UploadForm and IngestStatus into a cohesive upload-and-ingest workflow page.
 */
export default function UploadPage() {
  const [uploadResult, setUploadResult] = useState(null);

  return (
    <div className="p-6 max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Upload Source</h1>
        <p className="text-sm text-gray-500 mt-1">
          Upload a document to generate wiki pages from its content.
        </p>
      </div>

      <UploadForm onUploadComplete={setUploadResult} />
      <IngestStatus uploadResult={uploadResult} />
    </div>
  );
}
