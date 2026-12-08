import { useEffect, useState } from 'react';
import styles from './DisplayModeToggle.module.css';

export type DisplayMode = 'grid' | 'cascade';

const STORAGE_KEY = 'docBrowserDisplayMode';

interface DisplayModeToggleProps {
  onChange?: (mode: DisplayMode) => void;
  initial?: DisplayMode;
}

export function DisplayModeToggle({ onChange, initial }: DisplayModeToggleProps) {
  const [mode, setMode] = useState<DisplayMode>(() => {
    if (initial) return initial;
    const stored = localStorage.getItem(STORAGE_KEY);
    return stored === 'cascade' ? 'cascade' : 'grid';
  });

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, mode);
    onChange?.(mode);
  }, [mode, onChange]);

  return (
    <div className={styles.toggle} role="radiogroup" aria-label="Display mode">
      <button
        className={`${styles.button} ${mode === 'grid' ? styles.active : ''}`}
        onClick={() => setMode('grid')}
        role="radio"
        aria-checked={mode === 'grid'}
        aria-label="Grid view"
        title="Grid view"
      >
        &#x229E;
      </button>
      <button
        className={`${styles.button} ${mode === 'cascade' ? styles.active : ''}`}
        onClick={() => setMode('cascade')}
        role="radio"
        aria-checked={mode === 'cascade'}
        aria-label="Cascade view"
        title="Cascade view"
      >
        &#x2630;
      </button>
    </div>
  );
}
