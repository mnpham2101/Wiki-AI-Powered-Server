import { useState } from 'react';
import { KnowledgeDocument } from '@/types';
import styles from './DocumentMetadata.module.css';

interface DocumentMetadataProps {
  document: KnowledgeDocument;
}

export function DocumentMetadata({ document }: DocumentMetadataProps) {
  const [open, setOpen] = useState(false);

  return (
    <div className={styles.metadata}>
      <button className={styles.toggle} onClick={() => setOpen(!open)}>
        <span className={`${styles.arrow} ${open ? styles.open : ''}`}>&#9654;</span>
        Metadata
      </button>
      {open && (
        <div className={styles.content}>
          <div className={styles.row}>
            <span className={styles.rowLabel}>Author</span>
            <span className={styles.rowValue}>{document.author}</span>
          </div>
          <div className={styles.row}>
            <span className={styles.rowLabel}>Uploaded</span>
            <span className={styles.rowValue}>{new Date(document.uploadedAt).toLocaleDateString()}</span>
          </div>
          <div className={styles.row}>
            <span className={styles.rowLabel}>Format</span>
            <span className={styles.rowValue}>{document.format}</span>
          </div>
          <div className={styles.row}>
            <span className={styles.rowLabel}>Chunks</span>
            <span className={styles.rowValue}>{document.chunks.length}</span>
          </div>
          <div className={styles.row}>
            <span className={styles.rowLabel}>Trust Level</span>
            <span className={styles.rowValue}>{document.trustLevel} / 5 ({document.trustSource})</span>
          </div>
          {document.tags && document.tags.length > 0 && (
            <div className={styles.row}>
              <span className={styles.rowLabel}>Tags</span>
              <span className={styles.rowValue}>{document.tags.join(', ')}</span>
            </div>
          )}
          <div className={styles.timeline}>
            {document.versions.slice().reverse().map((v) => (
              <div key={v.version} className={`${styles.timelineItem} ${v.active ? styles.active : ''}`}>
                <span>{v.version}</span>
                <span>{v.date}</span>
                {v.changelog && <span>- {v.changelog}</span>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
