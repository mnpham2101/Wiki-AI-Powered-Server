export type UserRole = 'system_admin' | 'workspace_admin' | 'knowledge_curator' | 'editor' | 'viewer';

export interface User {
  id: string;
  displayName: string;
  role: UserRole;
  email?: string;
  avatarUrl?: string;
  createdAt?: string;
  lastLogin?: string;
  status?: 'active' | 'deactivated';
}

export interface DocumentVersion {
  version: string;
  date: string;
  active: boolean;
  changelog?: string;
}

export interface DocumentChunk {
  id: string;
  content: string;
  type: 'text' | 'table' | 'code' | 'image' | 'diagram';
  headingPath?: string[];
}

export interface KnowledgeDocument {
  id: string;
  title: string;
  author: string;
  uploadedAt: string;
  format: 'PDF' | 'DOCX' | 'TXT' | 'MD';
  trustLevel: 1 | 2 | 3 | 4 | 5;
  trustSource: string;
  chunks: DocumentChunk[];
  version: string;
  versions: DocumentVersion[];
  tags?: string[];
  summary?: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  citations?: Citation[];
  metadata?: ResponseMetadata;
  cancelled?: boolean;
}

export interface Citation {
  id: string;
  label: string;
  type: 'core' | 'user_document' | 'web';
  documentId: string;
  documentTitle: string;
  excerpt: string;
  trustLevel: number;
  chunkId?: string;
}

export interface ResponseMetadata {
  trustLevel: 'high' | 'medium' | 'low';
  confidence: 'high' | 'medium' | 'low';
  sourceSummary: string;
  detailLevel: 'concise' | 'standard' | 'report';
  tokensInput: number;
  tokensOutput: number;
}

export interface ChatSession {
  id: string;
  title: string;
  createdAt: string;
  messageCount: number;
  contextTurns: number;
  messages: ChatMessage[];
}

export interface Notification {
  id: string;
  type: string;
  title: string;
  body: string;
  timestamp: string;
  read: boolean;
  targetView?: string;
  roles: UserRole[];
}

export interface TipOfTheDay {
  id: string;
  title: string;
  body: string;
  sourceCitation: string;
  trustBadge: 'verified' | 'reviewed';
  articleUrl?: string;
}
