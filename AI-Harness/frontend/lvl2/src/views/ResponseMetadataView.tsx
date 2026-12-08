import { useAuth } from '@/context/AuthContext';
import { useChat } from '@/context/ChatContext';
import { ResponseMetadata } from '@/types';
import styles from './ResponseMetadataView.module.css';

const DETAIL_LABELS: Record<string, string> = {
  concise: 'Concise',
  standard: 'Standard',
  report: 'Report',
};

function LevelPill({ level }: { level: 'high' | 'medium' | 'low' }) {
  const cls =
    level === 'high' ? styles.pillHigh : level === 'medium' ? styles.pillMedium : styles.pillLow;
  return <span className={cls}>{level.charAt(0).toUpperCase() + level.slice(1)}</span>;
}

function MetadataCard({
  index,
  metadata,
  showTokens,
}: {
  index: number;
  metadata: ResponseMetadata;
  showTokens: boolean;
}) {
  return (
    <div className={styles.card}>
      <p className={styles.cardHeader}>Response #{index + 1}</p>

      <div className={styles.row}>
        <span className={styles.label}>Trust</span>
        <LevelPill level={metadata.trustLevel} />
      </div>

      <div className={styles.row}>
        <span className={styles.label}>Confidence</span>
        <LevelPill level={metadata.confidence} />
      </div>

      <div className={styles.row}>
        <span className={styles.label}>Sources</span>
        <span className={styles.value}>{metadata.sourceSummary}</span>
      </div>

      <div className={styles.row}>
        <span className={styles.label}>Detail level</span>
        <span className={styles.value}>{DETAIL_LABELS[metadata.detailLevel] ?? metadata.detailLevel}</span>
      </div>

      {showTokens && (
        <div className={styles.tokens}>
          Input: {metadata.tokensInput.toLocaleString()} tokens &middot; Output:{' '}
          {metadata.tokensOutput.toLocaleString()} tokens
        </div>
      )}
    </div>
  );
}

export default function ResponseMetadataView() {
  const { messages } = useChat();
  const { currentUser } = useAuth();

  const assistantMessages = messages.filter((m) => m.role === 'assistant' && m.metadata);
  const showTokens = currentUser?.role !== 'viewer';

  if (assistantMessages.length === 0) {
    return (
      <div className={styles.container}>
        <div className={styles.empty}>Submit a question to see response metadata</div>
      </div>
    );
  }

  return (
    <div className={styles.container}>
      {assistantMessages.map((msg, i) => (
        <MetadataCard
          key={msg.id}
          index={i}
          metadata={msg.metadata!}
          showTokens={showTokens}
        />
      ))}
    </div>
  );
}
