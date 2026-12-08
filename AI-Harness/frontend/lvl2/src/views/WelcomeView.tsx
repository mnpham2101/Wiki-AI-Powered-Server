import { useState, useEffect } from 'react';
import { useAuth } from '@/context/AuthContext';
import { mockApi } from '@/mocks/api';
import { KnowledgeDocument, TipOfTheDay } from '@/types';
import { TipCard } from '@/components/welcome/TipCard';
import { SuggestedReadsCarousel } from '@/components/welcome/SuggestedReadsCarousel';
import { QuickAccessNav } from '@/components/welcome/QuickAccessNav';
import styles from './WelcomeView.module.css';

function getGreeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 18) return 'Good afternoon';
  return 'Good evening';
}

function formatDate(): string {
  return new Date().toLocaleDateString('en-US', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });
}

export default function WelcomeView() {
  const { currentUser } = useAuth();
  const [tip, setTip] = useState<TipOfTheDay | null>(null);
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);

  useEffect(() => {
    mockApi.getTip().then(setTip);
    mockApi.getDocuments({ pageSize: 10 }).then((res) => setDocuments(res.items));
  }, []);

  return (
    <div className={styles.container}>
      <header className={styles.greetingBanner}>
        <h1 className={styles.greeting}>
          {getGreeting()}, {currentUser?.displayName ?? 'User'}
        </h1>
        <p className={styles.date}>{formatDate()}</p>
      </header>

      {tip && (
        <section>
          <h2 className={styles.sectionTitle}>Tip of the Day</h2>
          <TipCard tip={tip} />
        </section>
      )}

      {documents.length > 0 && (
        <SuggestedReadsCarousel documents={documents} />
      )}

      <section>
        <h2 className={styles.sectionTitle}>Quick Access</h2>
        <QuickAccessNav />
      </section>
    </div>
  );
}
