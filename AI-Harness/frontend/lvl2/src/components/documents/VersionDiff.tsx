import { DocumentChunk } from '@/types';
import styles from './VersionDiff.module.css';

interface VersionDiffProps {
  leftLabel: string;
  rightLabel: string;
  leftChunks: DocumentChunk[];
  rightChunks: DocumentChunk[];
  onClose: () => void;
}

function chunkText(chunks: DocumentChunk[]): string[] {
  return chunks.flatMap((c) => c.content.split('\n'));
}

function computeDiff(leftLines: string[], rightLines: string[]): { left: DiffLine[]; right: DiffLine[] } {
  const left: DiffLine[] = [];
  const right: DiffLine[] = [];
  const maxLen = Math.max(leftLines.length, rightLines.length);

  for (let i = 0; i < maxLen; i++) {
    const l = i < leftLines.length ? leftLines[i] : undefined;
    const r = i < rightLines.length ? rightLines[i] : undefined;

    if (l === r) {
      left.push({ text: l ?? '', type: 'same' });
      right.push({ text: r ?? '', type: 'same' });
    } else {
      left.push({ text: l ?? '', type: l !== undefined ? 'removed' : 'empty' });
      right.push({ text: r ?? '', type: r !== undefined ? 'added' : 'empty' });
    }
  }

  return { left, right };
}

interface DiffLine {
  text: string;
  type: 'same' | 'added' | 'removed' | 'empty';
}

function DiffPane({ lines }: { lines: DiffLine[] }) {
  return (
    <div className={styles.diffPane}>
      {lines.map((line, i) => (
        <span
          key={i}
          className={`${styles.line} ${
            line.type === 'removed' ? styles.lineRemoved :
            line.type === 'added' ? styles.lineAdded : ''
          }`}
        >
          {line.text || ' '}
        </span>
      ))}
    </div>
  );
}

export function VersionDiff({ leftLabel, rightLabel, leftChunks, rightChunks, onClose }: VersionDiffProps) {
  const { left, right } = computeDiff(chunkText(leftChunks), chunkText(rightChunks));

  return (
    <div>
      <div className={styles.close}>
        <button className={styles.closeButton} onClick={onClose}>Close diff</button>
      </div>
      <div className={styles.diffContainer}>
        <div className={styles.diffHeader}>{leftLabel}</div>
        <div className={styles.diffHeader}>{rightLabel}</div>
        <DiffPane lines={left} />
        <DiffPane lines={right} />
      </div>
    </div>
  );
}
