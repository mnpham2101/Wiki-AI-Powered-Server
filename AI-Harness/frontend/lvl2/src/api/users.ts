import type { UserRole } from '@/types';
import { request } from './http';

export interface UserOut {
  user_id: string;
  display_name: string;
  role: UserRole;
  workspace_path: string;
  created_at: string;
}

export interface UserCreate {
  user_id: string;
  display_name: string;
  role: UserRole;
}

export const listUsers = () => request<UserOut[]>('/users');
export const getUser = (userId: string) =>
  request<UserOut>(`/users/${encodeURIComponent(userId)}`, { headers: { 'X-User-Id': userId } });
export const createUser = (body: UserCreate) =>
  request<UserOut>('/users', { method: 'POST', body: JSON.stringify(body) });
export const deleteUser = (userId: string) =>
  request<void>(`/users/${encodeURIComponent(userId)}`, { method: 'DELETE' });
