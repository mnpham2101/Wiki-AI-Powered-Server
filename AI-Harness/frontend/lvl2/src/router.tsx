import { createBrowserRouter, Navigate } from 'react-router-dom';
import { lazy, Suspense, type ReactNode } from 'react';
import { CommonPage } from '@/pages/CommonPage';
import { useAuth } from '@/context/AuthContext';
import { UserSession } from '@/context/UserSession';
import type { UserRole } from '@/types';

const LoginPage = lazy(() => import('@/pages/LoginPage').then((m) => ({ default: m.LoginPage })));

const ROLE_HIERARCHY: UserRole[] = ['viewer', 'editor', 'knowledge_curator', 'workspace_admin', 'system_admin'];
function hasMinRole(userRole: UserRole, minRole: UserRole): boolean {
  return ROLE_HIERARCHY.indexOf(userRole) >= ROLE_HIERARCHY.indexOf(minRole);
}
const WelcomeView = lazy(() => import('@/views/WelcomeView'));
const ResponseContentView = lazy(() => import('@/views/ResponseContentView'));
const SessionHistoryView = lazy(() => import('@/views/SessionHistoryView'));
const ResponseMetadataView = lazy(() => import('@/views/ResponseMetadataView'));
const DocumentBrowserView = lazy(() => import('@/views/DocumentBrowserView'));
const ProfileView = lazy(() => import('@/views/ProfileView'));
const NotificationsView = lazy(() => import('@/views/NotificationsView'));
const SystemManagementView = lazy(() => import('@/views/SystemManagementView'));

function Lazy({ children }: { children: ReactNode }) {
  return <Suspense fallback={<div style={{ padding: 'var(--spacing-xl)' }}>Loading...</div>}>{children}</Suspense>;
}

function AuthGuard({ children }: { children: ReactNode }) {
  const { isAuthenticated } = useAuth();
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function RoleGuard({ children, minRole, roles }: { children: ReactNode; minRole?: UserRole; roles?: UserRole[] }) {
  const { currentUser } = useAuth();
  if (!currentUser) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(currentUser.role)) return <Navigate to="/" replace />;
  if (minRole && !hasMinRole(currentUser.role, minRole)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export const router = createBrowserRouter([
  {
    path: '/login',
    element: <Lazy><LoginPage /></Lazy>,
  },
  {
    path: '/',
    element: <AuthGuard><UserSession><CommonPage /></UserSession></AuthGuard>,
    children: [
      { index: true, element: <Lazy><WelcomeView /></Lazy> },
      { path: 'chat', element: <Lazy><ResponseContentView /></Lazy> },
      { path: 'history', element: <Lazy><SessionHistoryView /></Lazy> },
      { path: 'metadata', element: <RoleGuard minRole="editor"><Lazy><ResponseMetadataView /></Lazy></RoleGuard> },
      { path: 'documents', element: <Lazy><DocumentBrowserView /></Lazy> },
      { path: 'profile', element: <Lazy><ProfileView /></Lazy> },
      { path: 'notifications', element: <Lazy><NotificationsView /></Lazy> },
      { path: 'admin', element: <RoleGuard roles={['system_admin', 'workspace_admin']}><Lazy><SystemManagementView /></Lazy></RoleGuard> },
    ],
  },
  {
    path: '*',
    element: <Navigate to="/" replace />,
  },
]);
