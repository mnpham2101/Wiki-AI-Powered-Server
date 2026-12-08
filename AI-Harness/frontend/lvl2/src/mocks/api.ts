import { ChatMessage, ChatSession, KnowledgeDocument, Notification, TipOfTheDay, User, UserRole } from '../types';
import { mockDocuments } from './knowledge/documents';
import { mockNotifications } from './notifications';
import { mockSessions } from './sessions';
import { getTipOfTheDay } from './tips';
import { mockUsers } from './users';

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function randomDelay(): Promise<void> {
  return delay(200 + Math.random() * 300);
}

const mockResponses: Record<string, { content: string; citations: ChatMessage['citations']; metadata: ChatMessage['metadata'] }> = {
  default: {
    content: 'Based on the available knowledge base documents, I can provide the following information.\n\nThe system follows established governance processes with clear approval workflows and escalation paths. All changes must go through the Change Advisory Board for review, with different approval levels depending on the impact of the change [K1].\n\nFor technical implementation details, the architecture uses an event-driven pattern that decouples services through an event bus, enabling independent scaling and fault isolation [K2].',
    citations: [
      {
        id: 'cit_new_1',
        label: 'K1',
        type: 'core',
        documentId: 'doc_001',
        documentTitle: 'Process Governance Framework',
        excerpt: 'All process changes must follow the Change Advisory Board (CAB) approval workflow.',
        trustLevel: 5,
        chunkId: 'doc_001_c2',
      },
      {
        id: 'cit_new_2',
        label: 'K2',
        type: 'core',
        documentId: 'doc_002',
        documentTitle: 'Software Architecture Design Guide',
        excerpt: 'The event-driven architecture pattern decouples producers from consumers through an event bus.',
        trustLevel: 5,
        chunkId: 'doc_002_c3',
      },
    ],
    metadata: {
      trustLevel: 'high',
      confidence: 'high',
      sourceSummary: '2 knowledge base sources (trust 5)',
      detailLevel: 'standard',
      tokensInput: 3200,
      tokensOutput: 450,
    },
  },
};

export interface DocumentFilters {
  format?: string;
  trustLevel?: number;
  tags?: string[];
  search?: string;
  page?: number;
  pageSize?: number;
}

export interface PaginatedResult<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

export class MockApiService {
  private currentUser: User = mockUsers[0];

  setCurrentUser(user: User): void {
    this.currentUser = user;
  }

  async getDocuments(filters?: DocumentFilters): Promise<PaginatedResult<KnowledgeDocument>> {
    await randomDelay();
    let docs = [...mockDocuments];

    if (filters?.format) {
      docs = docs.filter((d) => d.format === filters.format);
    }
    if (filters?.trustLevel) {
      docs = docs.filter((d) => d.trustLevel >= filters.trustLevel!);
    }
    if (filters?.tags?.length) {
      docs = docs.filter((d) => filters.tags!.some((t) => d.tags?.includes(t)));
    }
    if (filters?.search) {
      const q = filters.search.toLowerCase();
      docs = docs.filter((d) => d.title.toLowerCase().includes(q) || d.summary?.toLowerCase().includes(q));
    }

    const page = filters?.page ?? 1;
    const pageSize = filters?.pageSize ?? 10;
    const start = (page - 1) * pageSize;

    return {
      items: docs.slice(start, start + pageSize),
      total: docs.length,
      page,
      pageSize,
      totalPages: Math.ceil(docs.length / pageSize),
    };
  }

  async getDocument(id: string): Promise<KnowledgeDocument | null> {
    await randomDelay();
    return mockDocuments.find((d) => d.id === id) ?? null;
  }

  async queryChat(
    _prompt: string,
    _detailLevel: 'concise' | 'standard' | 'report' = 'standard'
  ): Promise<ChatMessage> {
    await delay(400 + Math.random() * 400);
    const resp = mockResponses.default;
    return {
      id: `msg_${Date.now()}`,
      role: 'assistant',
      content: resp.content,
      timestamp: new Date().toISOString(),
      citations: resp.citations,
      metadata: resp.metadata,
    };
  }

  streamResponse(
    _prompt: string,
    onChunk: (token: string) => void,
    onComplete: (message: ChatMessage) => void
  ): { cancel: () => void } {
    const resp = mockResponses.default;
    const fullContent = resp.content;
    let index = 0;
    let cancelled = false;

    const intervalId = setInterval(() => {
      if (cancelled || index >= fullContent.length) {
        clearInterval(intervalId);
        if (!cancelled) {
          onComplete({
            id: `msg_${Date.now()}`,
            role: 'assistant',
            content: fullContent,
            timestamp: new Date().toISOString(),
            citations: resp.citations,
            metadata: resp.metadata,
          });
        }
        return;
      }
      const chunkSize = 1 + Math.floor(Math.random() * 3);
      const token = fullContent.slice(index, index + chunkSize);
      index += chunkSize;
      onChunk(token);
    }, 20 + Math.random() * 30);

    return {
      cancel: () => {
        cancelled = true;
        clearInterval(intervalId);
      },
    };
  }

  async getSession(id: string): Promise<ChatSession | null> {
    await randomDelay();
    return mockSessions.find((s) => s.id === id) ?? null;
  }

  async getSessions(): Promise<ChatSession[]> {
    await randomDelay();
    return mockSessions.map(({ messages: _messages, ...rest }) => ({
      ...rest,
      messages: [],
    }));
  }

  async getTip(): Promise<TipOfTheDay> {
    await randomDelay();
    return getTipOfTheDay();
  }

  async getUser(): Promise<User> {
    await randomDelay();
    return this.currentUser;
  }

  async getNotifications(role?: UserRole): Promise<Notification[]> {
    await randomDelay();
    const filterRole = role ?? this.currentUser.role;
    return mockNotifications.filter((n) => n.roles.includes(filterRole));
  }
}

export const mockApi = new MockApiService();
