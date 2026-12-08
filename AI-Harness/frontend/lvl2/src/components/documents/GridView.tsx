import { KnowledgeDocument } from '@/types';
import { DocumentCard } from './DocumentCard';
import styles from './GridView.module.css';

interface GridViewProps {
  documents: KnowledgeDocument[];
  onSelect: (doc: KnowledgeDocument) => void;
  hasMore?: boolean;
  onLoadMore?: () => void;
}

export function GridView({ documents, onSelect, hasMore, onLoadMore }: GridViewProps) {
  if (documents.length === 0) {
    return <div className={styles.empty}>No documents found.</div>;
  }

  return (
    <>
      <div className={styles.grid}>
        {documents.map((doc, i) => (
          <div
            key={doc.id}
            className={styles.cardWrapper}
            style={{ animationDelay: `${i * 50}ms` }}
          >
            <DocumentCard document={doc} onClick={onSelect} />
          </div>
        ))}
      </div>
      {hasMore && (
        <div className={styles.loadMore}>
          <button className={styles.loadMoreButton} onClick={onLoadMore}>
            Load more
          </button>
        </div>
      )}
    </>
  );
}
