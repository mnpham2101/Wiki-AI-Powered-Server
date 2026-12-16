import { useState, useEffect, useCallback } from 'react';
import { useAuth } from '@/context/AuthContext';
import CurationPanel from '@/components/curation/CurationPanel';
import { mockApi } from '@/mocks/api';
import { Notification } from '@/types';
import styles from './NotificationsView.module.css';

const typeIcons: Record<string, string> = {
  security_alert: '🔒',
  budget_warning: '💰',
  new_user: '👤',
  material_review: '📄',
  tip_approval: '📄',
  document_processed: '📄',
  document_failed: '📄',
  usage_alert: '📊',
  announcement: '📢',
  new_knowledge: '📚',
};

function relativeTime(timestamp: string): string {
  const now = Date.now();
  const then = new Date(timestamp).getTime();
  const diffMs = now - then;
  const minutes = Math.floor(diffMs / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} minute${minutes === 1 ? '' : 's'} ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} hour${hours === 1 ? '' : 's'} ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days} day${days === 1 ? '' : 's'} ago`;
  const months = Math.floor(days / 30);
  return `${months} month${months === 1 ? '' : 's'} ago`;
}

export default function NotificationsView() {
  const { currentUser } = useAuth();
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [readIds, setReadIds] = useState<Set<string>>(new Set());

  useEffect(() => {
    if (!currentUser) return;
    mockApi.getNotifications(currentUser.role).then((data) => {
      setNotifications(data);
      setReadIds(new Set(data.filter((n) => n.read).map((n) => n.id)));
    });
  }, [currentUser]);

  const markAllRead = useCallback(() => {
    setReadIds(new Set(notifications.map((n) => n.id)));
  }, [notifications]);

  const handleClick = useCallback((notif: Notification) => {
    setReadIds((prev) => {
      const next = new Set(prev);
      next.add(notif.id);
      return next;
    });
  }, []);

  if (!currentUser) return null;

  return (
    <div className={styles.container}>
      <div className={styles.headerRow}>
        <h1 className={styles.title}>Notifications</h1>
        <button className={styles.markAllBtn} onClick={markAllRead}>
          Mark all as read
        </button>
      </div>

      {currentUser.role === 'knowledge_curator' && <CurationPanel />}

      {notifications.length === 0 ? (
        <div className={styles.emptyState}>
          <div className={styles.emptyIcon}>{'🔔'}</div>
          <div className={styles.emptyText}>No notifications</div>
        </div>
      ) : (
        <div className={styles.list}>
          {notifications.map((notif) => {
            const isRead = readIds.has(notif.id);
            return (
              <div
                key={notif.id}
                className={`${styles.card} ${!isRead ? styles.cardUnread : ''}`}
                onClick={() => handleClick(notif)}
              >
                <div className={styles.iconCol}>
                  {typeIcons[notif.type] || '📢'}
                </div>
                <div className={styles.bodyCol}>
                  <div className={styles.cardHeader}>
                    <span className={styles.cardTitle}>{notif.title}</span>
                    {!isRead && <span className={styles.unreadDot} />}
                  </div>
                  <div className={styles.cardBody}>{notif.body}</div>
                  <div className={styles.timestamp}>{relativeTime(notif.timestamp)}</div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
