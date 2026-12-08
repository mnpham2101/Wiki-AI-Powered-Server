import { useEffect, useRef } from 'react';
import { useChat } from '@/context/ChatContext';
import { MessageBubble } from '@/components/chat/MessageBubble';
import styles from './ResponseContentView.module.css';

const promptSuggestions = [
  'What are the security requirements for our system?',
  'Explain the architecture decision records process',
  'How should we approach performance testing?',
];

export default function ResponseContentView() {
  const { messages, isStreaming, streamingContent } = useChat();
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages, streamingContent]);

  if (messages.length === 0 && !isStreaming) {
    return (
      <div className={styles.emptyState}>
        <h2 className={styles.emptyTitle}>Start a conversation</h2>
        <p className={styles.emptySubtitle}>
          Ask questions about your knowledge base documents
        </p>
        <div className={styles.suggestions}>
          {promptSuggestions.map((s, i) => (
            <div key={i} className={styles.suggestionChip}>{s}</div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className={styles.container} ref={scrollRef}>
      <div className={styles.messageList}>
        {messages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} />
        ))}

        {isStreaming && (
          <MessageBubble
            message={{
              id: 'streaming',
              role: 'assistant',
              content: streamingContent,
              timestamp: new Date().toISOString(),
            }}
            isStreaming
            streamingContent={streamingContent}
          />
        )}
      </div>
    </div>
  );
}
