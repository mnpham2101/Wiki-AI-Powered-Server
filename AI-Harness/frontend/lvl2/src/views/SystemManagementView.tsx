import { useState, useMemo } from 'react';
import { useAuth } from '@/context/AuthContext';
import SystemStats from '@/components/admin/SystemStats';
import UserTable from '@/components/admin/UserTable';
import ConfigPanel from '@/components/admin/ConfigPanel';
import styles from './SystemManagementView.module.css';

const ALL_SECTIONS = ['Statistics', 'Users', 'Configuration'] as const;
type SectionId = (typeof ALL_SECTIONS)[number];

export default function SystemManagementView() {
  const { currentUser } = useAuth();
  const isSystemAdmin = currentUser?.role === 'system_admin';

  const sections = useMemo(() => {
    if (isSystemAdmin) return [...ALL_SECTIONS];
    return ['Users'] as SectionId[];
  }, [isSystemAdmin]);

  const [active, setActive] = useState<SectionId>(sections[0]);

  return (
    <div className={styles.container}>
      <div className={styles.nav}>
        {sections.map((s) => (
          <button
            key={s}
            className={`${styles.navBtn} ${active === s ? styles.navBtnActive : ''}`}
            onClick={() => setActive(s)}
          >
            {s}
          </button>
        ))}
      </div>
      <div className={styles.content}>
        {active === 'Statistics' && <SystemStats />}
        {active === 'Users' && <UserTable />}
        {active === 'Configuration' && <ConfigPanel />}
      </div>
    </div>
  );
}
