import styles from './CitationBadge.module.css';

interface CitationBadgeProps {
  label: string;
  type: 'core' | 'user_document' | 'web';
  onClick?: () => void;
}

const typeClass: Record<CitationBadgeProps['type'], string> = {
  core: styles.core,
  user_document: styles.userDocument,
  web: styles.web,
};

export function CitationBadge({ label, type, onClick }: CitationBadgeProps) {
  return (
    <button
      className={`${styles.badge} ${typeClass[type]}`}
      onClick={onClick}
      type="button"
      title={`Citation ${label}`}
    >
      {label}
    </button>
  );
}
