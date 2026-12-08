import styles from './FileCard.module.css';

interface FileCardProps {
  filename: string;
  description?: string;
  fileType?: 'document' | 'spreadsheet' | 'code';
  onClick?: () => void;
}

const icons: Record<string, string> = {
  document: '\u{1F4C4}',
  spreadsheet: '\u{1F4CA}',
  code: '\u{1F4BB}',
};

export function FileCard({ filename, description, fileType = 'document', onClick }: FileCardProps) {
  return (
    <button className={styles.card} onClick={onClick} type="button">
      <span className={styles.icon}>{icons[fileType]}</span>
      <div className={styles.info}>
        <span className={styles.name}>{filename}</span>
        {description && <span className={styles.desc}>{description}</span>}
      </div>
    </button>
  );
}
