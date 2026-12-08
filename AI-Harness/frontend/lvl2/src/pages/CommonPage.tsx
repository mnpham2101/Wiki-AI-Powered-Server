import { Outlet } from 'react-router-dom';
import { BrandGradientBar } from '@/components/common/BrandGradientBar';
import { HeaderPanel } from '@/components/common/HeaderPanel';
import { VerticalTabBar } from '@/components/common/VerticalTabBar';
import { PromptPanel } from '@/components/common/PromptPanel';
import styles from './CommonPage.module.css';

export function CommonPage() {
  return (
    <div className={styles.layout}>
      <div className={styles.brandBar}>
        <BrandGradientBar />
      </div>
      <div className={styles.header}>
        <HeaderPanel />
      </div>
      <div className={styles.tabBar}>
        <VerticalTabBar />
      </div>
      <main className={styles.content}>
        <Outlet />
      </main>
      <div className={styles.prompt}>
        <PromptPanel />
      </div>
    </div>
  );
}
