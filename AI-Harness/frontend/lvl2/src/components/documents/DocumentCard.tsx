import { KnowledgeDocument } from '@/types';
import styles from './DocumentCard.module.css';

const FORMAT_GRADIENTS: Record<string, string> = {
  PDF: 'linear-gradient(135deg, #e74c3c, #c0392b)',
  DOCX: 'linear-gradient(135deg, #2980b9, #2471a3)',
  TXT: 'linear-gradient(135deg, #7f8c8d, #616a6b)',
  MD: 'linear-gradient(135deg, #8e44ad, #7d3c98)',
};

const FORMAT_ICONS: Record<string, string> = {
  PDF: 'PDF',
  DOCX: 'DOC',
  TXT: 'TXT',
  MD: 'MD',
};

interface DocumentCardProps {
  document: KnowledgeDocument;
  variant?: 'default' | 'compact';
  onClick?: (doc: KnowledgeDocument) => void;
  style?: React.CSSProperties;
  className?: string;
}

export function DocumentCard({ document, variant = 'default', onClick, style, className }: DocumentCardProps) {
  const trustClass = `trust${document.trustLevel}` as keyof typeof styles;

  return (
    <div
      className={`${styles.card} ${variant === 'compact' ? styles.compact : ''} ${className ?? ''}`}
      style={style}
      onClick={() => onClick?.(document)}
      role="button"
      tabIndex={0}
      aria-label={`${document.title} - ${document.format} - Trust level ${document.trustLevel}`}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onClick?.(document);
        }
      }}
    >
      <div className={styles.thumbnail}>
        <div
          className={styles.thumbnailInner}
          style={{ background: FORMAT_GRADIENTS[document.format] || FORMAT_GRADIENTS.TXT }}
        >
          <span className={styles.fileIcon}>{FORMAT_ICONS[document.format] || 'FILE'}</span>
        </div>
      </div>
      <div className={styles.info}>
        <div className={styles.title} title={document.title}>{document.title}</div>
        <div className={styles.meta}>
          <span className={`${styles.badge} ${styles.formatBadge}`}>{document.format}</span>
          <span className={`${styles.badge} ${styles.trustBadge} ${styles[trustClass] || ''}`}>
            T{document.trustLevel}
          </span>
          <span className={styles.date}>
            {new Date(document.uploadedAt).toLocaleDateString()}
          </span>
        </div>
      </div>
    </div>
  );
}
