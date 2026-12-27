import { useCallback, useEffect, useRef, useState, type ChangeEvent } from 'react';
import { approveEmbedding, deleteFile, getFileText, listFiles, replaceFile, uploadFile, type DocumentOut } from '@/api/files';
import { requestCuration } from '@/api/curation';
import styles from './MaterialsTab.module.css';

type RowStatus = 'pending' | 'indexing' | 'indexed' | 'failed';
const toRowStatus: Record<DocumentOut['status'], RowStatus> = { uploaded: 'pending', embedded: 'indexed', failed: 'failed' };
const statusClass: Record<RowStatus, string> = {
  pending: styles.badgePending,
  indexing: styles.badgeIndexing,
  indexed: styles.badgeIndexed,
  failed: styles.badgeFailed,
};
const VERSION_RE = /^\d+(\.\d+)*$/;
const ACCEPT = '.md,.txt,.pdf,.html,.svg';

function suggestCoreVersion(filename: string): string {
  const stem = filename.replace(/\.[^.]+$/, '');
  return /_v(\d+(?:\.\d+)*)$/.exec(stem)?.[1] ?? '';
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function MaterialsTab() {
  const [docs, setDocs] = useState<DocumentOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ title: string; text: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [url, setUrl] = useState('');
  const [approving, setApproving] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const replaceRef = useRef<HTMLInputElement>(null);
  const replaceTarget = useRef<string | null>(null);

  const run = useCallback(async (action: () => Promise<unknown>) => {
    setError(null);
    setNotice(null);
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

  const handleRequestReview = (doc: DocumentOut) => {
    if (doc.doc_version) {
      void run(async () => {
        const out = await requestCuration(doc.doc_id);
        setNotice(`${out.filename} v${out.version} sent to knowledge curators as ${out.core_filename}`);
      });
      return;
    }
    const answer = window.prompt(`Core-KB version for ${doc.filename} (e.g. 11.12)`, suggestCoreVersion(doc.filename));
    const coreVersion = answer?.trim();
    if (!coreVersion) return;
    if (!VERSION_RE.test(coreVersion)) {
      setNotice(null);
      setError('Version must look like 11.12');
      return;
    }
    void run(async () => {
      const out = await requestCuration(doc.doc_id, coreVersion);
      setNotice(`${out.filename} v${out.version} sent to knowledge curators as ${out.core_filename}`);
    });
  };
  const handleApprove = (docId: string) => {
    setApproving(docId);
    void run(() => approveEmbedding(docId)).finally(() => setApproving(null));
  };
  const handleDelete = (docId: string) => void run(() => deleteFile(docId));
  const handleView = (doc: DocumentOut) =>
    void run(async () => setPreview({ title: `${doc.filename} (v${doc.version})`, text: await getFileText(doc.doc_id) }));

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
    const files = Array.from(e.dataTransfer.files ?? []);
    void run(async () => { for (const f of files) await uploadFile(f); });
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
              <td>
                {doc.doc_version ? (
                  <>
                    v{doc.doc_version}
                    <div style={{ fontSize: '0.75em', opacity: 0.6 }}>rev {doc.version}</div>
                  </>
                ) : (
                  <>v{doc.version}</>
                )}
              </td>
              <td>{formatSize(doc.size_bytes)}</td>
              <td>{doc.created_at.slice(0, 10)}</td>
              <td>
                <span className={`${styles.badge} ${statusClass[toRowStatus[doc.status]]}`}>{toRowStatus[doc.status]}</span>
              </td>
              <td>
                <div className={styles.actions}>
                  <button className={styles.btnView} onClick={() => handleView(doc)}>View</button>
                  <button className={styles.btnReplace} onClick={() => startReplace(doc)}>Replace</button>
                  {doc.status !== 'embedded' && (
                    <button className={styles.btnPrimary} disabled={approving === doc.doc_id} onClick={() => handleApprove(doc.doc_id)}>
                      {approving === doc.doc_id ? 'Embedding…' : 'Approve for embedding'}
                    </button>
                  )}
                  <button className={styles.btnReplace} onClick={() => handleRequestReview(doc)}>Request review</button>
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
      {notice && <div className={styles.notice}>{notice}</div>}
      {preview && <pre className={styles.preview} aria-label={preview.title}>{preview.text}</pre>}

      <div
        className={`${styles.dropZone} ${isDragging ? styles.dragging : ''}`}
        onClick={() => fileRef.current?.click()}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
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
