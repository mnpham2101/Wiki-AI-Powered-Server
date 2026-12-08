import { useNavigate } from 'react-router-dom';
import styles from './QuickAccessNav.module.css';

const items = [
  {
    icon: '💬',
    label: 'Start Chatting',
    description: 'Ask questions and get AI-powered answers from your knowledge base.',
    path: '/chat',
  },
  {
    icon: '📄',
    label: 'Browse Documents',
    description: 'Explore and manage the uploaded documents and curated knowledge.',
    path: '/documents',
  },
  {
    icon: '👤',
    label: 'My Profile',
    description: 'View and update your account settings and preferences.',
    path: '/profile',
  },
];

export function QuickAccessNav() {
  const navigate = useNavigate();

  return (
    <nav className={styles.grid} aria-label="Quick access">
      {items.map((item) => (
        <button
          key={item.path}
          className={styles.card}
          onClick={() => navigate(item.path)}
          type="button"
        >
          <span className={styles.icon} aria-hidden="true">{item.icon}</span>
          <h3 className={styles.label}>{item.label}</h3>
          <p className={styles.description}>{item.description}</p>
        </button>
      ))}
    </nav>
  );
}
