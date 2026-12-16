import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '@/context/AuthContext';
import { createUser, deleteUser, listUsers, type UserOut } from '@/api/users';
import { UserRole } from '@/types';
import styles from './UserTable.module.css';

const allRoles: UserRole[] = ['system_admin', 'workspace_admin', 'knowledge_curator', 'editor', 'viewer'];

const roleBadgeClass: Record<UserRole, string> = {
  system_admin: styles.badgeAdmin,
  workspace_admin: styles.badgeWorkspace,
  knowledge_curator: styles.badgeCurator,
  editor: styles.badgeEditor,
  viewer: styles.badgeViewer,
};

const roleLabels: Record<UserRole, string> = {
  system_admin: 'System Admin',
  workspace_admin: 'Workspace Admin',
  knowledge_curator: 'Knowledge Curator',
  editor: 'Editor',
  viewer: 'Viewer',
};

const PRIVILEGED: UserRole[] = ['system_admin', 'workspace_admin', 'knowledge_curator'];

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

export default function UserTable() {
  const { currentUser } = useAuth();
  const isSystemAdmin = currentUser?.role === 'system_admin';
  const assignableRoles = isSystemAdmin ? allRoles : allRoles.filter((r) => !PRIVILEGED.includes(r));

  const [users, setUsers] = useState<UserOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [formId, setFormId] = useState('');
  const [formName, setFormName] = useState('');
  const [formRole, setFormRole] = useState<UserRole>('viewer');

  const run = useCallback(async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
      setUsers(await listUsers());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => { void run(async () => undefined); }, [run]);

  const handleAdd = () => {
    if (!formId.trim() || !formName.trim()) return;
    void run(async () => {
      await createUser({ user_id: formId.trim(), display_name: formName.trim(), role: formRole });
      setFormId('');
      setFormName('');
      setFormRole('viewer');
      setShowForm(false);
    });
  };

  const handleRemove = (userId: string) => {
    if (!window.confirm(`Remove ${userId} and delete their workspace folder?`)) return;
    void run(() => deleteUser(userId));
  };

  const canRemove = (u: UserOut) => u.user_id !== currentUser?.id && (isSystemAdmin || !PRIVILEGED.includes(u.role));

  return (
    <div className={styles.section}>
      <div className={styles.sectionHeader}>
        <h2 className={styles.sectionTitle}>User Management</h2>
        <button className={styles.addBtn} onClick={() => setShowForm((v) => !v)}>
          {showForm ? 'Cancel' : 'Add User'}
        </button>
      </div>

      {showForm && (
        <div className={styles.inlineForm}>
          <input
            placeholder="User ID (a-z 0-9 _ -)"
            value={formId}
            onChange={(e) => setFormId(e.target.value)}
          />
          <input
            placeholder="Name"
            value={formName}
            onChange={(e) => setFormName(e.target.value)}
          />
          <select value={formRole} onChange={(e) => setFormRole(e.target.value as UserRole)}>
            {assignableRoles.map((r) => (
              <option key={r} value={r}>{roleLabels[r]}</option>
            ))}
          </select>
          <button className={styles.addBtn} onClick={handleAdd}>Add</button>
        </div>
      )}

      {error && <div className={styles.error}>{error}</div>}

      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Name</th>
              <th>User ID</th>
              <th>Role</th>
              <th>Registered</th>
              <th>Workspace</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.user_id}>
                <td>{u.display_name}</td>
                <td>{u.user_id}</td>
                <td>
                  <span className={`${styles.badge} ${roleBadgeClass[u.role]}`}>
                    {roleLabels[u.role]}
                  </span>
                </td>
                <td>{formatDate(u.created_at)}</td>
                <td>{u.workspace_path}</td>
                <td>
                  {canRemove(u) && (
                    <button className={styles.deactivateBtn} onClick={() => handleRemove(u.user_id)}>
                      Remove
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
