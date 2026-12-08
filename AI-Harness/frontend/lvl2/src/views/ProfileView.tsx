import { useState, useRef, useMemo } from 'react';
import { useAuth } from '@/context/AuthContext';
import { SettingsTab } from '@/components/profile/SettingsTab';
import { HistoryTab } from '@/components/profile/HistoryTab';
import { MaterialsTab } from '@/components/profile/MaterialsTab';
import styles from './ProfileView.module.css';

const ALL_TABS = ['Settings', 'History', 'Materials'] as const;
type TabId = (typeof ALL_TABS)[number];

export default function ProfileView() {
  const { currentUser } = useAuth();
  const visibleTabs = useMemo(() => {
    if (currentUser?.role === 'viewer') return ALL_TABS.filter((t) => t !== 'Materials');
    return [...ALL_TABS];
  }, [currentUser?.role]);

  const [activeTab, setActiveTab] = useState<TabId>('Settings');
  const prevIndex = useRef(0);

  const currentIndex = visibleTabs.indexOf(activeTab);
  const direction = currentIndex >= prevIndex.current ? 'right' : 'left';

  const handleTab = (tab: TabId) => {
    prevIndex.current = visibleTabs.indexOf(activeTab);
    setActiveTab(tab);
  };

  return (
    <div className={styles.container}>
      <div className={styles.tabRow}>
        {visibleTabs.map((tab) => (
          <button
            key={tab}
            className={`${styles.tabButton} ${activeTab === tab ? styles.tabButtonActive : ''}`}
            onClick={() => handleTab(tab)}
          >
            {tab}
          </button>
        ))}
      </div>
      <div className={styles.contentArea}>
        <div
          key={activeTab}
          className={`${styles.slide} ${direction === 'right' ? styles.slideFromRight : styles.slideFromLeft}`}
        >
          {activeTab === 'Settings' && <SettingsTab />}
          {activeTab === 'History' && <HistoryTab />}
          {activeTab === 'Materials' && <MaterialsTab />}
        </div>
      </div>
    </div>
  );
}
