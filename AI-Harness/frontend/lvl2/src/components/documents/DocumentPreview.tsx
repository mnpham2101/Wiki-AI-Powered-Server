import { useState } from 'react';
import { KnowledgeDocument, DocumentChunk } from '@/types';
import { VersionSelector } from './VersionSelector';
import { VersionDiff } from './VersionDiff';
import { DocumentMetadata } from './DocumentMetadata';
import styles from './DocumentPreview.module.css';

interface DocumentPreviewProps {
  document: KnowledgeDocument | null;
}

function ChunkRenderer({ chunk }: { chunk: DocumentChunk }) {
  const headingLabel = chunk.headingPath?.join(' > ');

  const contentClass =
    chunk.type === 'code' ? styles.chunkCode :
    chunk.type === 'table' ? styles.chunkTable :
    styles.chunkText;

  return (
    <div className={styles.chunk}>
      {headingLabel && <div className={styles.chunkHeading}>{headingLabel}</div>}
      <div className={contentClass}>{chunk.content}</div>
    </div>
  );
}

export function DocumentPreview({ document }: DocumentPreviewProps) {
  const [selectedVersion, setSelectedVersion] = useState<string | null>(null);
  const [showDiff, setShowDiff] = useState(false);

  if (!document) {
    return <div className={styles.empty}>Select a document</div>;
  }

  const activeVersion = document.versions.find((v) => v.active)?.version ?? document.version;
  const currentVersion = selectedVersion ?? activeVersion;
  const canCompare = currentVersion !== activeVersion;

  return (
    <div className={styles.preview}>
      <div className={styles.header}>
        <div className={styles.titleRow}>
          <h2 className={styles.title}>{document.title}</h2>
          <span className={`${styles.badge} ${styles.formatBadge}`}>{document.format}</span>
          <span className={`${styles.badge} ${styles.trustBadge}`}>Trust {document.trustLevel}</span>
        </div>
        <div className={styles.authorDate}>
          {document.author} &middot; {new Date(document.uploadedAt).toLocaleDateString()}
        </div>
        {document.versions.length > 1 && (
          <VersionSelector
            versions={document.versions}
            selected={currentVersion}
            onSelect={(v) => { setSelectedVersion(v); setShowDiff(false); }}
            onCompare={() => setShowDiff(!showDiff)}
            compareEnabled={canCompare}
          />
        )}
      </div>

      <div className={styles.content}>
        {showDiff && canCompare ? (
          <VersionDiff
            leftLabel={currentVersion}
            rightLabel={`${activeVersion} (active)`}
            leftChunks={document.chunks}
            rightChunks={document.chunks}
            onClose={() => setShowDiff(false)}
          />
        ) : (
          <>
            {document.chunks.map((chunk) => (
              <ChunkRenderer key={chunk.id} chunk={chunk} />
            ))}
          </>
        )}
        <DocumentMetadata document={document} />
      </div>
    </div>
  );
}
