import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChatSession } from '@/types';
import { mockApi } from '@/mocks/api';
import styles from './HistoryTab.module.css';

export function HistoryTab() {
  const navigate = useNavigate();
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [search, setSearch] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'open' | 'closed'>('all');

  useEffect(() => {
    mockApi.getSessions().then(setSessions);
  }, []);

  const filtered = useMemo(() => {
    let result = sessions;
    if (search) {
      const q = search.toLowerCase();
      result = result.filter((s) => s.title.toLowerCase().includes(q));
    }
    if (dateFrom) {
      result = result.filter((s) => s.createdAt >= dateFrom);
    }
    if (dateTo) {
      result = result.filter((s) => s.createdAt <= dateTo + 'T23:59:59Z');
    }
    if (statusFilter === 'open') {
      result = result.filter((s) => s.messageCount < 5);
    } else if (statusFilter === 'closed') {
      result = result.filter((s) => s.messageCount >= 5);
    }
    return result;
  }, [sessions, search, dateFrom, dateTo, statusFilter]);

  const exportData = (format: 'json' | 'csv') => {
    let content: string;
    let mime: string;
    if (format === 'json') {
      content = JSON.stringify(filtered, null, 2);
      mime = 'application/json';
    } else {
      const header = 'ID,Title,Date,Messages\n';
      const rows = filtered.map((s) => `${s.id},"${s.title}",${s.createdAt},${s.messageCount}`).join('\n');
      content = header + rows;
      mime = 'text/csv';
    }
    const blob = new Blob([content], { type: mime });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `history.${format}`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <div className={styles.container}>
      <div className={styles.searchRow}>
        <input
          className={styles.searchInput}
          placeholder="Search questions..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      <div className={styles.filterGroup}>
        <input className={styles.filterInput} type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        <span>to</span>
        <input className={styles.filterInput} type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        <select className={styles.select} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value as 'all' | 'open' | 'closed')}>
          <option value="all">All</option>
          <option value="open">Open</option>
          <option value="closed">Closed</option>
        </select>
      </div>

      <div className={styles.list}>
        {filtered.map((session) => (
          <div key={session.id} className={styles.item} onClick={() => navigate('/chat')}>
            <div className={styles.itemHeader}>
              <span className={styles.itemTitle}>{session.title}</span>
              <span className={styles.timestamp}>{new Date(session.createdAt).toLocaleDateString()}</span>
            </div>
            <span className={styles.preview}>
              {session.messages?.[1]?.content?.slice(0, 100) || 'No preview available'}...
            </span>
            <span className={styles.sessionBadge}>{session.id}</span>
          </div>
        ))}
      </div>

      <div className={styles.exportRow}>
        <button className={styles.btnExport} onClick={() => exportData('json')}>Export as JSON</button>
        <button className={styles.btnExport} onClick={() => exportData('csv')}>Export as CSV</button>
      </div>
    </div>
  );
}
