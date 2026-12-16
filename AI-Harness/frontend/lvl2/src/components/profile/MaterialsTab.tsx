import { useCallback, useEffect, useRef, useState, type ChangeEvent } from 'react';
import { deleteFile, getFileText, listFiles, replaceFile, uploadFile, type DocumentOut } from '@/api/files';
import styles from './MaterialsTab.module.css';

type RowStatus = 'pending' | 'indexing' | 'indexed' | 'failed';
const toRowStatus: Record<DocumentOut['status'], RowStatus> = { uploaded: 'pending', embedded: 'indexed', failed: 'failed' };
const statusClass: Record<RowStatus, string> = {
  pending: styles.badgePending,
  indexing: styles.badgeIndexing,
  indexed: styles.badgeIndexed,
  failed: styles.badgeFailed,
};
const ACCEPT = '.md,.txt,.pdf,.html,.svg';

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function MaterialsTab() {
  const [docs, setDocs] = useState<DocumentOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ title: string; text: string } | null>(null);
  const [url, setUrl] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);
  const replaceRef = useRef<HTMLInputElement>(null);
  const replaceTarget = useRef<string | null>(null);

  const run = useCallback(async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
      setDocs(await listFiles());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => { void run(async () => undefined); }, [run]);

  const handleUpload = (e: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    e.target.value = '';
    void run(async () => { for (const f of files) await uploadFile(f); });
  };
  const startReplace = (doc: DocumentOut) => {
    const input = replaceRef.current;
    if (!input) return;
    replaceTarget.current = doc.doc_id;
    input.accept = `.${doc.filename.split('.').pop()}`;
    input.click();
  };

  const handleReplace = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    const docId = replaceTarget.current;
    replaceTarget.current = null;
    if (!file || !docId) return;
    void run(() => replaceFile(docId, file));
  };

  const handleDelete = (docId: string) => void run(() => deleteFile(docId));
  const handleView = (doc: DocumentOut) =>
    void run(async () => setPreview({ title: `${doc.filename} (v${doc.version})`, text: await getFileText(doc.doc_id) }));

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
            <th>Version</th>
            <th>Size</th>
            <th>Upload Date</th>
            <th>Status</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {docs.map((doc) => (
            <tr key={doc.doc_id}>
              <td>{doc.filename}</td>
              <td>{doc.filename.split('.').pop()?.toUpperCase()}</td>
              <td>v{doc.version}</td>
              <td>{formatSize(doc.size_bytes)}</td>
              <td>{doc.created_at.slice(0, 10)}</td>
              <td>
                <span className={`${styles.badge} ${statusClass[toRowStatus[doc.status]]}`}>{toRowStatus[doc.status]}</span>
              </td>
              <td>
                <div className={styles.actions}>
                  <button className={styles.btnView} onClick={() => handleView(doc)}>View</button>
                  <button className={styles.btnReplace} onClick={() => startReplace(doc)}>Replace</button>
                  <button className={styles.btnDelete} onClick={() => handleDelete(doc.doc_id)}>Delete</button>
                  {doc.status === 'failed' && (
                    <button className={styles.btnReindex} disabled title="Embedding arrives in Phase 4">Re-index</button>
                  )}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <input ref={replaceRef} type="file" hidden onChange={handleReplace} />

      {error && <div className={styles.error}>{error}</div>}
      {preview && <pre className={styles.preview} aria-label={preview.title}>{preview.text}</pre>}

      <div className={styles.dropZone} onClick={() => fileRef.current?.click()}>
        Drag &amp; drop files here or click to browse
        <input
          ref={fileRef}
          type="file"
          accept={ACCEPT}
          multiple
          hidden
          onChange={handleUpload}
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
