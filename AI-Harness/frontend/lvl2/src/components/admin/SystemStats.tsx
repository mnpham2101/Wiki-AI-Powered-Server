import styles from './SystemStats.module.css';

const loginData = [
  { day: 'Mon', value: 42 },
  { day: 'Tue', value: 58 },
  { day: 'Wed', value: 35 },
  { day: 'Thu', value: 71 },
  { day: 'Fri', value: 63 },
  { day: 'Sat', value: 22 },
  { day: 'Sun', value: 18 },
];

const maxLogin = Math.max(...loginData.map((d) => d.value));

export default function SystemStats() {
  return (
    <div className={styles.section}>
      <h2 className={styles.sectionTitle}>System Statistics</h2>

      <div className={styles.grid}>
        <div className={styles.statCard}>
          <div className={styles.statIcon}>{'👥'}</div>
          <div className={styles.statContent}>
            <span className={styles.statValue}>27</span>
            <span className={styles.statLabel}>Total Users &middot; 24 active, 3 deactivated</span>
          </div>
        </div>
        <div className={styles.statCard}>
          <div className={styles.statIcon}>{'🟢'}</div>
          <div className={styles.statContent}>
            <span className={styles.statValue}>
              7<span className={styles.liveDot} />
            </span>
            <span className={styles.statLabel}>Active Sessions</span>
          </div>
        </div>
        <div className={styles.statCard}>
          <div className={styles.statIcon}>{'📊'}</div>
          <div className={styles.statContent}>
            <span className={styles.statValue}>342</span>
            <span className={styles.statLabel}>Requests Today</span>
          </div>
        </div>
        <div className={styles.statCard}>
          <div className={styles.statIcon}>{'⏱️'}</div>
          <div className={styles.statContent}>
            <span className={styles.statValue}>1.2s</span>
            <span className={styles.statLabel}>Avg Response Time</span>
          </div>
        </div>
      </div>

      <div className={styles.chartSection}>
        <div className={styles.chartLabel}>Login Frequency (Last 7 Days)</div>
        <div className={styles.barChart}>
          {loginData.map((d) => (
            <div key={d.day} className={styles.barWrapper}>
              <span className={styles.barValue}>{d.value}</span>
              <div
                className={styles.bar}
                style={{ height: `${(d.value / maxLogin) * 100}%` }}
              />
              <span className={styles.barLabel}>{d.day}</span>
            </div>
          ))}
        </div>
      </div>

      <div className={styles.costSummary}>
        <strong>LLM Cost Summary:</strong> Total tokens: 1.2M &middot; Cost: $23.45 &middot; Top user: Editor User ($8.12)
      </div>
    </div>
  );
}
