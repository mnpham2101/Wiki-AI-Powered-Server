import { useState } from 'react';
import { useAuth } from '@/context/AuthContext';
import { mockUsers } from '@/mocks/users';
import { User, UserRole } from '@/types';
import styles from './UserTable.module.css';

const extraMockUsers: User[] = [
  {
    id: 'user_005',
    email: 'curator@wiki.local',
    displayName: 'Knowledge Curator',
    role: 'knowledge_curator',
    createdAt: '2024-04-05T14:00:00Z',
    lastLogin: '2026-12-06T08:20:00Z',
    status: 'active',
  },
  {
    id: 'user_006',
    email: 'analyst@wiki.local',
    displayName: 'Data Analyst',
    role: 'editor',
    createdAt: '2024-07-12T10:30:00Z',
    lastLogin: '2026-12-04T17:00:00Z',
    status: 'active',
  },
  {
    id: 'user_007',
    email: 'intern@wiki.local',
    displayName: 'Intern User',
    role: 'viewer',
    createdAt: '2025-09-01T08:00:00Z',
    lastLogin: '2026-11-20T12:00:00Z',
    status: 'deactivated',
  },
];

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

  const [users, setUsers] = useState<User[]>([...mockUsers, ...extraMockUsers]);
  const [showForm, setShowForm] = useState(false);
  const [formName, setFormName] = useState('');
  const [formEmail, setFormEmail] = useState('');
  const [formRole, setFormRole] = useState<UserRole>('viewer');

  const handleDeactivate = (userId: string) => {
    setUsers((prev) =>
      prev.map((u) =>
        u.id === userId
          ? { ...u, status: u.status === 'active' ? 'deactivated' : 'active' }
          : u
      )
    );
  };

  const handleRoleChange = (userId: string, role: UserRole) => {
    setUsers((prev) => prev.map((u) => (u.id === userId ? { ...u, role } : u)));
  };

  const handleAdd = () => {
    if (!formName.trim() || !formEmail.trim()) return;
    const newUser: User = {
      id: `user_${Date.now()}`,
      email: formEmail,
      displayName: formName,
      role: formRole,
      createdAt: new Date().toISOString(),
      lastLogin: new Date().toISOString(),
      status: 'active',
    };
    setUsers((prev) => [...prev, newUser]);
    setFormName('');
    setFormEmail('');
    setFormRole('viewer');
    setShowForm(false);
  };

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
            placeholder="Name"
            value={formName}
            onChange={(e) => setFormName(e.target.value)}
          />
          <input
            placeholder="Email"
            type="email"
            value={formEmail}
            onChange={(e) => setFormEmail(e.target.value)}
          />
          <select value={formRole} onChange={(e) => setFormRole(e.target.value as UserRole)}>
            {allRoles.map((r) => (
              <option key={r} value={r}>{roleLabels[r]}</option>
            ))}
          </select>
          <button className={styles.addBtn} onClick={handleAdd}>Add</button>
        </div>
      )}

      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Name</th>
              <th>Email</th>
              <th>Role</th>
              <th>Registered</th>
              <th>Last Login</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <tr key={user.id}>
                <td>{user.displayName}</td>
                <td>{user.email}</td>
                <td>
                  <span className={`${styles.badge} ${roleBadgeClass[user.role]}`}>
                    {roleLabels[user.role]}
                  </span>
                </td>
                <td>{formatDate(user.createdAt)}</td>
                <td>{formatDate(user.lastLogin)}</td>
                <td>
                  <span
                    className={`${styles.badge} ${
                      user.status === 'active' ? styles.badgeActive : styles.badgeDeactivated
                    }`}
                  >
                    {user.status}
                  </span>
                </td>
                <td>
                  <button
                    className={styles.deactivateBtn}
                    onClick={() => handleDeactivate(user.id)}
                  >
                    {user.status === 'active' ? 'Deactivate' : 'Activate'}
                  </button>
                  {isSystemAdmin && (
                    <select
                      className={styles.roleSelect}
                      value={user.role}
                      onChange={(e) => handleRoleChange(user.id, e.target.value as UserRole)}
                    >
                      {allRoles.map((r) => (
                        <option key={r} value={r}>{roleLabels[r]}</option>
                      ))}
                    </select>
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
