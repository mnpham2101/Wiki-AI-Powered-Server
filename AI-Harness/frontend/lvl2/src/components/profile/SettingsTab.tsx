import { useState } from 'react';
import { useAuth } from '@/context/AuthContext';
import { useTheme } from '@/context/ThemeContext';
import { UserRole } from '@/types';
import styles from './SettingsTab.module.css';

const ALL_ROLES: UserRole[] = ['system_admin', 'workspace_admin', 'knowledge_curator', 'editor', 'viewer'];

export function SettingsTab() {
  const { currentUser, switchRole } = useAuth();
  const { mode, setMode } = useTheme();

  const [displayName, setDisplayName] = useState(currentUser?.displayName ?? '');
  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [toast, setToast] = useState<string | null>(null);
  const [detailLevel, setDetailLevel] = useState<string>(() => localStorage.getItem('wiki-ai-detail-level') || 'standard');

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3000);
  };

  const handleSaveName = () => showToast('Display name saved');

  const handleChangePassword = () => {
    if (!currentPw || !newPw || newPw !== confirmPw) {
      showToast('Please fill all fields and ensure passwords match');
      return;
    }
    setCurrentPw('');
    setNewPw('');
    setConfirmPw('');
    showToast('Password changed successfully');
  };

  const handleDetailLevel = (val: string) => {
    setDetailLevel(val);
    localStorage.setItem('wiki-ai-detail-level', val);
  };

  return (
    <div className={styles.container}>
      {/* Account */}
      <div className={styles.section}>
        <h3 className={styles.sectionTitle}>Account</h3>
        <div className={styles.field}>
          <label className={styles.label}>Display Name</label>
          <div className={styles.fieldRow}>
            <input className={styles.input} value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
            <button className={styles.btnSave} onClick={handleSaveName}>Save</button>
          </div>
        </div>
        <div className={styles.field}>
          <label className={styles.label}>Avatar</label>
          <div className={styles.fieldRow}>
            <div className={styles.avatar}>
              {currentUser?.avatarUrl
                ? <img src={currentUser.avatarUrl} alt="avatar" />
                : currentUser?.displayName?.charAt(0).toUpperCase() ?? '?'}
            </div>
            <button className={styles.btnSecondary} onClick={() => {}}>Change Avatar</button>
          </div>
        </div>
      </div>

      {/* Security */}
      <div className={styles.section}>
        <h3 className={styles.sectionTitle}>Security</h3>
        <div className={styles.field}>
          <label className={styles.label}>Change Password</label>
          <input className={styles.input} type="password" placeholder="Current password" value={currentPw} onChange={(e) => setCurrentPw(e.target.value)} />
          <input className={styles.input} type="password" placeholder="New password" value={newPw} onChange={(e) => setNewPw(e.target.value)} />
          <input className={styles.input} type="password" placeholder="Confirm new password" value={confirmPw} onChange={(e) => setConfirmPw(e.target.value)} />
          <button className={styles.btnSave} onClick={handleChangePassword}>Save Password</button>
        </div>
        <div className={styles.field}>
          <label className={styles.label}>Connected Accounts</label>
          <div className={styles.connectedRow}>
            <span>Google</span>
            <button className={styles.btnSecondary}>Connect</button>
          </div>
          <div className={styles.connectedRow}>
            <span>GitHub</span>
            <button className={styles.btnSecondary}>Connect</button>
          </div>
        </div>
        <div className={styles.field}>
          <label className={styles.label}>Active Sessions</label>
          <div className={styles.fieldRow}>
            <span>1 active session</span>
            <button className={styles.btnDanger}>Sign out all devices</button>
          </div>
        </div>
      </div>

      {/* Preferences */}
      <div className={styles.section}>
        <h3 className={styles.sectionTitle}>Preferences</h3>
        <div className={styles.field}>
          <label className={styles.label}>Default Detail Level</label>
          <select className={styles.select} value={detailLevel} onChange={(e) => handleDetailLevel(e.target.value)}>
            <option value="concise">Concise</option>
            <option value="standard">Standard</option>
            <option value="report">Report</option>
          </select>
        </div>
        <div className={styles.field}>
          <label className={styles.label}>Theme</label>
          <div className={styles.radioGroup}>
            {(['light', 'dark', 'system'] as const).map((m) => (
              <label key={m} className={styles.radioLabel}>
                <input type="radio" name="theme" checked={mode === m} onChange={() => setMode(m)} />
                {m.charAt(0).toUpperCase() + m.slice(1)}
              </label>
            ))}
          </div>
        </div>
        <div className={styles.field}>
          <label className={styles.label}>Notifications</label>
          <div className={styles.checkRow}><input type="checkbox" defaultChecked /> Email — System alerts</div>
          <div className={styles.checkRow}><input type="checkbox" defaultChecked /> In-app — System alerts</div>
          <div className={styles.checkRow}><input type="checkbox" /> Email — Document updates</div>
          <div className={styles.checkRow}><input type="checkbox" defaultChecked /> In-app — Document updates</div>
        </div>
        <div className={styles.field}>
          <label className={styles.label}>Language</label>
          <select className={styles.select} disabled>
            <option>English (Coming soon)</option>
          </select>
        </div>
      </div>

      {/* Developer Tools */}
      <div className={`${styles.section} ${styles.devSection}`}>
        <h3 className={styles.sectionTitle}>Developer Tools — Role Switcher</h3>
        <p className={styles.devNote}>This section is for testing role-based visibility only</p>
        <div className={styles.field}>
          <select
            className={styles.select}
            value={currentUser?.role ?? 'viewer'}
            onChange={(e) => switchRole(e.target.value as UserRole)}
          >
            {ALL_ROLES.map((r) => (
              <option key={r} value={r}>{r}</option>
            ))}
          </select>
        </div>
      </div>

      {toast && <div className={styles.toast}>{toast}</div>}
    </div>
  );
}
