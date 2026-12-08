import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { UserRole } from '@/types';
import styles from './VerticalTabBar.module.css';

interface TabDef {
  icon: string;
  label: string;
  path: string;
  exact?: boolean;
  badge?: number;
  minRole?: UserRole;
  roles?: UserRole[];
}

const ROLE_HIERARCHY: UserRole[] = [
  'viewer',
  'editor',
  'knowledge_curator',
  'workspace_admin',
  'system_admin',
];

function hasMinRole(userRole: UserRole, minRole: UserRole): boolean {
  return ROLE_HIERARCHY.indexOf(userRole) >= ROLE_HIERARCHY.indexOf(minRole);
}

const tabs: TabDef[] = [
  { icon: '\u{1F3E0}', label: 'Home', path: '/', exact: true },
  { icon: '\u{1F4AC}', label: 'Chat', path: '/chat' },
  { icon: '\u{1F4CB}', label: 'History', path: '/history' },
  { icon: '\u{1F4CA}', label: 'Metadata', path: '/metadata', minRole: 'editor' },
  { icon: '\u{1F4C4}', label: 'Documents', path: '/documents' },
  { icon: '\u{1F464}', label: 'Profile', path: '/profile' },
  { icon: '\u{1F514}', label: 'Notifications', path: '/notifications', badge: 3 },
  { icon: '⚙️', label: 'Admin', path: '/admin', roles: ['system_admin', 'workspace_admin'] },
];

export function VerticalTabBar() {
  const { currentUser } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  if (!currentUser) return null;

  const userRole = currentUser.role;

  const visibleTabs = tabs.filter((tab) => {
    if (tab.roles && !tab.roles.includes(userRole)) return false;
    if (tab.minRole && !hasMinRole(userRole, tab.minRole)) return false;
    return true;
  });

  const isActive = (tab: TabDef) => {
    if (tab.exact) return location.pathname === tab.path;
    return location.pathname.startsWith(tab.path);
  };

  return (
    <nav className={styles.tabBar} aria-label="Main navigation">
      {visibleTabs.map((tab) => (
        <button
          key={tab.path}
          className={`${styles.tab} ${isActive(tab) ? styles.tabActive : ''}`}
          onClick={() => navigate(tab.path)}
          type="button"
          aria-label={tab.label}
          aria-current={isActive(tab) ? 'page' : undefined}
        >
          {tab.icon}
          {tab.badge != null && tab.badge > 0 && (
            <span className={styles.badge}>{tab.badge}</span>
          )}
          <span className={styles.tooltip}>{tab.label}</span>
        </button>
      ))}
    </nav>
  );
}
