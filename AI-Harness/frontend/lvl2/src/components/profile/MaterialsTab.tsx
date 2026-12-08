import { useRef, useState } from 'react';
import styles from './MaterialsTab.module.css';

interface UploadedDoc {
  id: string;
  name: string;
  format: string;
  size: string;
  uploadDate: string;
  status: 'pending' | 'indexing' | 'indexed' | 'failed';
}

const mockDocuments: UploadedDoc[] = [
  { id: 'ud1', name: 'Q4 Strategy Report.pdf', format: 'PDF', size: '2.4 MB', uploadDate: '2026-12-01', status: 'indexed' },
  { id: 'ud2', name: 'API Integration Guide.docx', format: 'DOCX', size: '1.1 MB', uploadDate: '2026-12-03', status: 'indexed' },
  { id: 'ud3', name: 'Meeting Notes Nov.txt', format: 'TXT', size: '45 KB', uploadDate: '2026-12-05', status: 'indexing' },
  { id: 'ud4', name: 'Architecture Overview.md', format: 'MD', size: '78 KB', uploadDate: '2026-12-06', status: 'pending' },
  { id: 'ud5', name: 'Legacy Migration Plan.pdf', format: 'PDF', size: '3.2 MB', uploadDate: '2026-11-28', status: 'failed' },
];

const statusClass: Record<UploadedDoc['status'], string> = {
  pending: styles.badgePending,
  indexing: styles.badgeIndexing,
  indexed: styles.badgeIndexed,
  failed: styles.badgeFailed,
};

export function MaterialsTab() {
  const [docs, setDocs] = useState(mockDocuments);
  const [url, setUrl] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);

  const handleDelete = (id: string) => {
    setDocs((prev) => prev.filter((d) => d.id !== id));
  };

  const handleReindex = (id: string) => {
    setDocs((prev) => prev.map((d) => (d.id === id ? { ...d, status: 'indexing' as const } : d)));
  };

  return (
    <div className={styles.container}>
      <div className={styles.storageBar}>
        <span className={styles.storageLabel}>2.1 GB / 5 GB used</span>
        <div className={styles.progressTrack}>
          <div className={styles.progressFill} style={{ width: '42%' }} />
        </div>
      </div>

      <table className={styles.table}>
        <thead>
          <tr>
            <th>Name</th>
            <th>Format</th>
            <th>Size</th>
            <th>Upload Date</th>
            <th>Status</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {docs.map((doc) => (
            <tr key={doc.id}>
              <td>{doc.name}</td>
              <td>{doc.format}</td>
              <td>{doc.size}</td>
              <td>{doc.uploadDate}</td>
              <td>
                <span className={`${styles.badge} ${statusClass[doc.status]}`}>{doc.status}</span>
              </td>
              <td>
                <div className={styles.actions}>
                  <button className={styles.btnDelete} onClick={() => handleDelete(doc.id)}>Delete</button>
                  {doc.status === 'failed' && (
                    <button className={styles.btnReindex} onClick={() => handleReindex(doc.id)}>Re-index</button>
                  )}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className={styles.dropZone} onClick={() => fileRef.current?.click()}>
        Drag &amp; drop files here or click to browse
        <input
          ref={fileRef}
          type="file"
          accept=".pdf,.docx,.txt,.md"
          multiple
          hidden
        />
      </div>

      <div className={styles.urlRow}>
        <input
          className={styles.urlInput}
          type="url"
          placeholder="Paste a URL for web link ingestion..."
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />
        <button className={styles.btnPrimary} onClick={() => setUrl('')}>Ingest URL</button>
      </div>
    </div>
  );
}
