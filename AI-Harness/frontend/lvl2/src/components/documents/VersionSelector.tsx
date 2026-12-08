import { DocumentVersion } from '@/types';
import styles from './VersionSelector.module.css';

interface VersionSelectorProps {
  versions: DocumentVersion[];
  selected: string;
  onSelect: (version: string) => void;
  onCompare?: () => void;
  compareEnabled?: boolean;
}

export function VersionSelector({ versions, selected, onSelect, onCompare, compareEnabled }: VersionSelectorProps) {
  return (
    <div className={styles.selector}>
      <span className={styles.label}>Version:</span>
      <select
        className={styles.select}
        value={selected}
        onChange={(e) => onSelect(e.target.value)}
      >
        {versions.map((v) => (
          <option key={v.version} value={v.version}>
            {v.version} ({v.date}){v.active ? ' - Active' : ''}
          </option>
        ))}
      </select>
      {versions.length > 1 && (
        <button
          className={styles.compareButton}
          onClick={onCompare}
          disabled={!compareEnabled}
          title="Compare with active version"
        >
          Diff
        </button>
      )}
    </div>
  );
}
