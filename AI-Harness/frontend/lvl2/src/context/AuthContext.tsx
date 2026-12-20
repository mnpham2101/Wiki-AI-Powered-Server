import { createContext, useContext, useState, useEffect, useCallback, type ReactNode } from 'react';
import { User } from '@/types';
import { ApiError } from '@/api/http';
import { getUser } from '@/api/users';

interface AuthContextValue {
  currentUser: User | null;
  isAuthenticated: boolean;
  login: (userId: string) => Promise<string | null>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

const STORAGE_KEY = 'wiki-ai-session-user';

export function AuthProvider({ children }: { children: ReactNode }) {
  const [currentUser, setCurrentUser] = useState<User | null>(() => {
    if (typeof window === 'undefined') return null;
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      return stored ? JSON.parse(stored) : null;
    } catch {
      return null;
    }
  });

  const isAuthenticated = currentUser !== null;

  // Returns null on success, or the text to show the user.
  const login = useCallback(async (userId: string): Promise<string | null> => {
    const id = userId.trim();
    try {
      const found = await getUser(id);
      const user: User = { id: found.user_id, displayName: found.display_name, role: found.role };
      setCurrentUser(user);
      localStorage.setItem(STORAGE_KEY, JSON.stringify(user));
      return null;
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        return `User "${id}" is not in the backend database. Use admin, curator, editor or viewer, or ask an admin to add it.`;
      }
      if (err instanceof ApiError) return `Sign-in failed: ${err.message}`;
      return 'Cannot reach the backend. Is the backend terminal running?';
    }
  }, []);

  const logout = useCallback(() => {
    setCurrentUser(null);
    localStorage.removeItem(STORAGE_KEY);
  }, []);

  useEffect(() => {
    const handleStorage = (e: StorageEvent) => {
      if (e.key === STORAGE_KEY) {
        try {
          setCurrentUser(e.newValue ? JSON.parse(e.newValue) : null);
        } catch {
          setCurrentUser(null);
        }
      }
    };
    window.addEventListener('storage', handleStorage);
    return () => window.removeEventListener('storage', handleStorage);
  }, []);

  return (
    <AuthContext.Provider value={{ currentUser, isAuthenticated, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
