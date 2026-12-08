import { createContext, useContext, useState, useCallback, type ReactNode } from 'react';
import { ChatMessage } from '@/types';
import { mockApi } from '@/mocks/api';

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

const ChatContext = createContext<ChatContextValue | undefined>(undefined);

export function ChatProvider({ children }: { children: ReactNode }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [streamingContent, setStreamingContent] = useState('');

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
    setStreamingContent('');
    let accumulated = '';
    await new Promise<void>((resolve) => {
      mockApi.streamResponse(
        prompt,
        (token) => {
          accumulated += token;
          setStreamingContent(accumulated);
        },
        (msg) => {
          setMessages((prev) => [...prev, msg]);
          setStreamingContent('');
          resolve();
        }
      );
    });
  }, []);

  const cancelStream = useCallback(() => {
    // Stub
  }, []);

  return (
    <ChatContext.Provider value={{ messages, currentSessionId, loadSession, newSession, sendMessage, isStreaming: false, streamingContent, cancelStream }}>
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
