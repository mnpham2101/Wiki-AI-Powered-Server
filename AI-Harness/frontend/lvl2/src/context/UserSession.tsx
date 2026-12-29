import type { ReactNode } from 'react';
import { useAuth } from '@/context/AuthContext';
import { ChatProvider } from '@/context/ChatContext';
import { OverlayProvider } from '@/context/OverlayContext';

export function UserSession({ children }: { children: ReactNode }) {
  const { currentUser } = useAuth();
  // The key remounts everything below on an account switch, so one user's chat cannot reach the next.
  return (
    <ChatProvider key={currentUser?.id}>
      <OverlayProvider>{children}</OverlayProvider>
    </ChatProvider>
  );
}
