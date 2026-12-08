import panelDay from '../../assets/images/login/panel-day.svg';
import panelNight from '../../assets/images/login/panel-night.svg';
import sunImg from '../../assets/images/login/sun.svg';
import moonImg from '../../assets/images/login/moon.svg';
import styles from '../../pages/LoginPage.module.css';

interface ScenePanelProps {
  nightMode: boolean;
}

export function ScenePanel({ nightMode }: ScenePanelProps) {
  return (
    <section className={styles.scenePanel} aria-labelledby="welcome-title">
      <div className={styles.landscapeScene} aria-hidden="true">
        <div className={styles.sceneSkyObjects}>
          <div
            className={styles.sceneSun}
            style={{
              backgroundImage: `url(${sunImg})`,
              transform: nightMode ? 'translate(26px, var(--celestial-drop))' : undefined,
              transitionDelay: nightMode ? '0ms' : '300ms',
            }}
          />
          <div
            className={styles.sceneMoon}
            style={{
              backgroundImage: `url(${moonImg})`,
              transform: nightMode ? 'translate(0, 0)' : 'translate(-24px, var(--celestial-drop))',
              transitionDelay: nightMode ? '350ms' : '0ms',
            }}
          />
        </div>
        <img className={`${styles.sceneLand} ${styles.sceneDay}`} src={panelDay} alt="" style={{ opacity: nightMode ? 0 : 1 }} />
        <img className={`${styles.sceneLand} ${styles.sceneNight}`} src={panelNight} alt="" style={{ opacity: nightMode ? 1 : 0 }} />
      </div>
      <div className={styles.sceneCopy}>
        <h2 id="welcome-title">Your Workspace</h2>
        <p>Sign in to manage tasks, track project progress, and collaborate with your team.</p>
      </div>
    </section>
  );
}
