import { User } from '../types';

interface MockUserWithCredentials extends User {
  password: string;
}

const mockUsersWithCredentials: MockUserWithCredentials[] = [
  {
    id: 'user_001',
    email: 'admin@wiki.local',
    password: 'admin123',
    displayName: 'Admin User',
    role: 'system_admin',
    avatarUrl: undefined,
    createdAt: '2024-01-15T09:00:00Z',
    lastLogin: '2026-12-07T14:30:00Z',
    status: 'active',
  },
  {
    id: 'user_002',
    email: 'wsadmin@wiki.local',
    password: 'admin123',
    displayName: 'Workspace Admin',
    role: 'workspace_admin',
    avatarUrl: undefined,
    createdAt: '2024-02-01T10:00:00Z',
    lastLogin: '2026-12-06T11:15:00Z',
    status: 'active',
  },
  {
    id: 'user_003',
    email: 'editor@wiki.local',
    password: 'editor123',
    displayName: 'Editor User',
    role: 'editor',
    avatarUrl: undefined,
    createdAt: '2024-03-10T08:30:00Z',
    lastLogin: '2026-12-07T16:45:00Z',
    status: 'active',
  },
  {
    id: 'user_004',
    email: 'viewer@wiki.local',
    password: 'viewer123',
    displayName: 'Viewer User',
    role: 'viewer',
    avatarUrl: undefined,
    createdAt: '2024-05-20T12:00:00Z',
    lastLogin: '2026-12-05T09:00:00Z',
    status: 'active',
  },
];

export const mockUsers: User[] = mockUsersWithCredentials.map(
  ({ password: _password, ...user }) => user
);

export function authenticateUser(email: string, password: string): User | null {
  const found = mockUsersWithCredentials.find(
    (u) => u.email === email && u.password === password
  );
  if (!found) return null;
  const { password: _password, ...user } = found;
  return user;
}
