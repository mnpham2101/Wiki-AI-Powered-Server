import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChatSession } from '@/types';
import { mockApi } from '@/mocks/api';
import { useChat } from '@/context/ChatContext';
import styles from './SessionHistoryView.module.css';

export default function SessionHistoryView() {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [loading, setLoading] = useState(true);
  const { currentSessionId, loadSession, newSession } = useChat();
  const navigate = useNavigate();

  useEffect(() => {
    mockApi.getSessions().then((data) => {
      setSessions(data);
      setLoading(false);
    });
  }, []);

  const handleNewChat = () => {
    newSession();
    navigate('/chat');
  };

  const handleSelectSession = async (id: string) => {
    await loadSession(id);
    navigate('/chat');
  };

  const formatDate = (iso: string) => {
    const d = new Date(iso);
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
  };

  if (loading) {
    return <div className={styles.container}>Loading sessions...</div>;
  }

  return (
    <div className={styles.container}>
      <button className={styles.newChatBtn} onClick={handleNewChat}>
        + New Chat
      </button>

      {sessions.length === 0 ? (
        <div className={styles.empty}>No past sessions yet</div>
      ) : (
        <div className={styles.list}>
          {sessions.map((session) => (
            <div
              key={session.id}
              className={`${styles.sessionCard} ${session.id === currentSessionId ? styles.sessionCardActive : ''}`}
              onClick={() => handleSelectSession(session.id)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') handleSelectSession(session.id);
              }}
            >
              <h3 className={styles.sessionTitle}>{session.title}</h3>
              <div className={styles.sessionMeta}>
                <span>{formatDate(session.createdAt)}</span>
                <span className={styles.badge}>{session.messageCount} messages</span>
                <span className={styles.contextBadge}>{session.contextTurns} turns in context</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
