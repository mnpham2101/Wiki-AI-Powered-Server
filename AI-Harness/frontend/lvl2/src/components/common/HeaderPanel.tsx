import { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import styles from './HeaderPanel.module.css';

function getInitials(name: string): string {
  return name
    .split(' ')
    .map((w) => w[0])
    .join('')
    .toUpperCase()
    .slice(0, 2);
}

export function HeaderPanel() {
  const { currentUser, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  const handleSignOut = () => {
    logout();
    navigate('/login');
  };

  return (
    <header className={styles.header}>
      <span className={styles.logo}>Wiki AI Power</span>

      {currentUser && (
        <div className={styles.avatarWrapper} ref={ref}>
          <button
            className={styles.avatar}
            onClick={() => setOpen((v) => !v)}
            aria-label="User menu"
            type="button"
          >
            {getInitials(currentUser.displayName)}
          </button>

          {open && (
            <div className={styles.dropdown}>
              <div className={styles.dropdownInfo}>
                <div className={styles.dropdownName}>{currentUser.displayName}</div>
                <div className={styles.dropdownEmail}>{currentUser.email}</div>
              </div>
              <button
                className={styles.dropdownItem}
                onClick={() => { navigate('/profile'); setOpen(false); }}
                type="button"
              >
                Profile
              </button>
              <button
                className={styles.dropdownItem}
                onClick={handleSignOut}
                type="button"
              >
                Sign Out
              </button>
            </div>
          )}
        </div>
      )}
    </header>
  );
}
