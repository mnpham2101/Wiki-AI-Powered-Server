import { useCallback, useEffect, useState } from 'react';
import { acceptCuration, getCurationBlob, listPendingCuration, rejectCuration, type CurationOut } from '@/api/curation';
import styles from './CurationPanel.module.css';

const PDF_URL_LIFETIME_MS = 60_000;

export default function CurationPanel() {
  const [items, setItems] = useState<CurationOut[]>([]);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ title: string; text: string } | null>(null);

  const run = useCallback(async (action: () => Promise<string | undefined>) => {
    try {
      setMessage((await action()) ?? null);
      setItems(await listPendingCuration());
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => { void run(async () => undefined); }, [run]);

  const decide = (item: CurationOut, accept: boolean) =>
    void run(async () => {
      const reason = reasons[item.doc_id] ?? '';
      const out = accept ? await acceptCuration(item.doc_id, reason) : await rejectCuration(item.doc_id, reason);
      setPreview(null);
      return accept ? `${out.filename} accepted → ${out.core_path}` : `${out.filename} rejected`;
    });

  // Content is untrusted user input: PDFs go to the browser viewer, everything else is shown as plain text.
  const view = (item: CurationOut) =>
    void run(async () => {
      const blob = await getCurationBlob(item.doc_id);
      if (item.filename.toLowerCase().endsWith('.pdf')) {
        const url = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
        window.open(url, '_blank');
        window.setTimeout(() => URL.revokeObjectURL(url), PDF_URL_LIFETIME_MS);
      } else {
        setPreview({ title: `${item.filename} → ${item.core_filename}`, text: await blob.text() });
      }
      return undefined;
    });

  return (
    <section className={styles.panel}>
      <h2 className={styles.title}>Core knowledge review ({items.length} pending)</h2>
      {message && <div className={styles.message}>{message}</div>}
      {items.length === 0 ? (
        <div className={styles.empty}>No documents waiting for review.</div>
      ) : (
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Document</th>
              <th>File version</th>
              <th>Core-KB version</th>
              <th>Uploaded by</th>
              <th>Requested</th>
              <th>Reason</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.doc_id}>
                <td>{item.filename}</td>
                <td>v{item.version}</td>
                <td>
                  v{item.core_version}
                  <div className={styles.coreFile}>{item.core_filename}</div>
                </td>
                <td>{item.owner_id}</td>
                <td>{item.created_at.slice(0, 10)}</td>
                <td>
                  <input
                    className={styles.reason}
                    placeholder="Reason (optional)"
                    value={reasons[item.doc_id] ?? ''}
                    onChange={(e) => setReasons((r) => ({ ...r, [item.doc_id]: e.target.value }))}
                  />
                </td>
                <td className={styles.actions}>
                  <button className={styles.view} onClick={() => view(item)}>View</button>
                  <button className={styles.accept} onClick={() => decide(item, true)}>Accept</button>
                  <button className={styles.reject} onClick={() => decide(item, false)}>Reject</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {preview && (
        <>
          <div className={styles.previewTitle}>{preview.title}</div>
          <pre className={styles.preview} aria-label={preview.title}>{preview.text}</pre>
        </>
      )}
    </section>
  );
}
