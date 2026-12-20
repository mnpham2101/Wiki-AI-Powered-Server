import { useEffect, useState } from 'react';
import { listUsers, type UserOut } from '@/api/users';
import styles from './ConfigPanel.module.css';

interface ToggleProps {
  label: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}

function Toggle({ label, checked, onChange }: ToggleProps) {
  return (
    <div className={styles.toggleRow}>
      <span className={styles.toggleLabel}>{label}</span>
      <label className={styles.toggle}>
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => onChange(e.target.checked)}
        />
        <span className={styles.slider} />
      </label>
    </div>
  );
}

export default function ConfigPanel() {
  const [guardrails, setGuardrails] = useState({
    contentFiltering: true,
    injectionDetection: true,
    outputValidation: false,
  });

  const [users, setUsers] = useState<UserOut[]>([]);
  const [budgets, setBudgets] = useState<Record<string, number>>({});

  useEffect(() => {
    listUsers().then(setUsers).catch(() => setUsers([]));
  }, []);

  const [features, setFeatures] = useState({
    streamingResponses: true,
    webSearch: false,
    fileGeneration: false,
  });

  return (
    <div className={styles.section}>
      <h2 className={styles.sectionTitle}>Configuration</h2>

      <div className={styles.subsection}>
        <h3 className={styles.subsectionTitle}>AI Guardrails</h3>
        <Toggle
          label="Content filtering"
          checked={guardrails.contentFiltering}
          onChange={(v) => setGuardrails((s) => ({ ...s, contentFiltering: v }))}
        />
        <Toggle
          label="Injection detection"
          checked={guardrails.injectionDetection}
          onChange={(v) => setGuardrails((s) => ({ ...s, injectionDetection: v }))}
        />
        <Toggle
          label="Output validation"
          checked={guardrails.outputValidation}
          onChange={(v) => setGuardrails((s) => ({ ...s, outputValidation: v }))}
        />
      </div>

      <div className={styles.subsection}>
        <h3 className={styles.subsectionTitle}>Per-User Token Budget</h3>
        {users.map((u) => (
          <div key={u.user_id} className={styles.budgetRow}>
            <span className={styles.budgetLabel}>{u.display_name}</span>
            <input
              type="number"
              className={styles.budgetInput}
              value={budgets[u.user_id] ?? 50000}
              onChange={(e) =>
                setBudgets((s) => ({ ...s, [u.user_id]: Number(e.target.value) }))
              }
            />
          </div>
        ))}
      </div>

      <div className={styles.subsection}>
        <h3 className={styles.subsectionTitle}>Feature Flags</h3>
        <Toggle
          label="Streaming responses"
          checked={features.streamingResponses}
          onChange={(v) => setFeatures((s) => ({ ...s, streamingResponses: v }))}
        />
        <Toggle
          label="Web search"
          checked={features.webSearch}
          onChange={(v) => setFeatures((s) => ({ ...s, webSearch: v }))}
        />
        <Toggle
          label="File generation"
          checked={features.fileGeneration}
          onChange={(v) => setFeatures((s) => ({ ...s, fileGeneration: v }))}
        />
      </div>
    </div>
  );
}
