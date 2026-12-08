import { ChatMessage, Citation } from '@/types';
import { RichRenderer } from './RichRenderer';
import { StreamingCursor } from './StreamingCursor';
import styles from './MessageBubble.module.css';

interface MessageBubbleProps {
  message: ChatMessage;
  isStreaming?: boolean;
  streamingContent?: string;
  onCitationClick?: (citation: Citation) => void;
  onImageClick?: (src: string) => void;
}

const trustColors: Record<string, string> = {
  high: styles.trustHigh,
  medium: styles.trustMedium,
  low: styles.trustLow,
};

export function MessageBubble({
  message,
  isStreaming,
  streamingContent,
  onCitationClick,
  onImageClick,
}: MessageBubbleProps) {
  if (message.role === 'user') {
    return (
      <div className={styles.row} data-role="user">
        <div className={styles.userBubble}>
          {message.content}
        </div>
      </div>
    );
  }

  const content = isStreaming ? (streamingContent ?? '') : message.content;
  const meta = message.metadata;

  return (
    <div className={styles.row} data-role="assistant">
      <div className={styles.assistantBubble}>
        {meta && (
          <span className={`${styles.trustBadge} ${trustColors[meta.trustLevel] ?? ''}`}>
            {meta.trustLevel} trust
          </span>
        )}

        <RichRenderer
          content={content}
          citations={message.citations}
          onCitationClick={onCitationClick}
          onImageClick={onImageClick}
        />

        {isStreaming && <StreamingCursor />}

        {message.cancelled && (
          <div className={styles.cancelledLabel}>
            {'⚠️'} Cancelled
          </div>
        )}

        {meta && !isStreaming && (
          <div className={styles.sourceSummary}>
            {meta.sourceSummary}
          </div>
        )}
      </div>
    </div>
  );
}
