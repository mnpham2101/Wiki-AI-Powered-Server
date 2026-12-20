import { createContext, useContext, useState, useCallback, type ReactNode } from 'react';
import { ChatMessage } from '@/types';
import { mockApi } from '@/mocks/api';
import { postChat } from '@/api/chat';
import { ApiError, currentUserId } from '@/api/http';

interface ChatContextValue {
  messages: ChatMessage[];
  currentSessionId: string | null;
  loadSession: (id: string) => Promise<void>;
  newSession: () => void;
  sendMessage: (prompt: string, detailLevel?: 'concise' | 'standard' | 'report') => Promise<void>;
  isStreaming: boolean;
  streamingContent: string;
  cancelStream: () => void;
}

function chatErrorText(err: unknown): string {
  if (!(err instanceof ApiError)) return 'Error: cannot reach the backend. Is the backend terminal running?';
  if (err.status === 401) {
    return `Error: the backend does not know user "${currentUserId()}". ` +
      'Log out and log in again. If it keeps happening, the backend may be using a different database (check SQLITE_PATH).';
  }
  return `Error: ${err.message}`;
}

const ChatContext = createContext<ChatContextValue | undefined>(undefined);

export function ChatProvider({ children }: { children: ReactNode }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const streamingContent = '';

  const loadSession = useCallback(async (id: string) => {
    const session = await mockApi.getSession(id);
    if (session) {
      setCurrentSessionId(session.id);
      setMessages(session.messages);
    }
  }, []);

  const newSession = useCallback(() => {
    setCurrentSessionId(null);
    setMessages([]);
  }, []);

  const sendMessage = useCallback(async (prompt: string, _detailLevel?: 'concise' | 'standard' | 'report') => {
    const userMsg: ChatMessage = {
      id: `msg_${Date.now()}`,
      role: 'user',
      content: prompt,
      timestamp: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setIsStreaming(true);
    try {
      const data = await postChat({ message: prompt, session_id: currentSessionId });
      setCurrentSessionId(data.session_id);
      setMessages((prev) => [
        ...prev,
        {
          id: `msg_${Date.now()}`,
          role: 'assistant',
          content: data.reply,
          timestamp: new Date().toISOString(),
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `msg_${Date.now()}`,
          role: 'assistant',
          content: chatErrorText(err),
          timestamp: new Date().toISOString(),
        },
      ]);
    } finally {
      setIsStreaming(false);
    }
  }, [currentSessionId]);

  const cancelStream = useCallback(() => {
    // Stub
  }, []);

  return (
    <ChatContext.Provider value={{ messages, currentSessionId, loadSession, newSession, sendMessage, isStreaming, streamingContent, cancelStream }}>
      {children}
    </ChatContext.Provider>
  );
}

export function useChat(): ChatContextValue {
  const ctx = useContext(ChatContext);
  if (!ctx) {
    throw new Error('useChat must be used within a ChatProvider');
  }
  return ctx;
}
