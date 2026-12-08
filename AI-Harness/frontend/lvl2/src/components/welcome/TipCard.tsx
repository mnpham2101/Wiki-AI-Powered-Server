import { TipOfTheDay } from '@/types';
import styles from './TipCard.module.css';

interface TipCardProps {
  tip: TipOfTheDay;
}

export function TipCard({ tip }: TipCardProps) {
  const badgeClass = tip.trustBadge === 'verified' ? styles.badgeVerified : styles.badgeReviewed;
  const badgeIcon = tip.trustBadge === 'verified' ? '✓' : '○';

  return (
    <article className={styles.card}>
      <h3 className={styles.title}>{tip.title}</h3>
      <p className={styles.body}>{tip.body}</p>
      <div className={styles.footer}>
        <span className={styles.citation}>Source: {tip.sourceCitation}</span>
        <span className={`${styles.badge} ${badgeClass}`}>
          {badgeIcon} {tip.trustBadge}
        </span>
      </div>
    </article>
  );
}
