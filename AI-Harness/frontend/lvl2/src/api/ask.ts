import { request } from './http';
import type { ChatMessage, Citation } from '@/types';

export type AskStrategy = 'dense' | 'sparse';
export interface AskSource { label: string; doc_id: string; version: number; source: string; chunk_index: number }
export interface AskResponse { answer: string; sources: AskSource[] }

export const ask = (question: string, strategy: AskStrategy = 'dense') =>
  request<AskResponse>('/ask', { method: 'POST', body: JSON.stringify({ question, strategy }) });

export function toAssistantMessage(res: AskResponse, now: Date = new Date()): ChatMessage {
  const citations: Citation[] = res.sources.map((s) => {
    const chunkId = `${s.doc_id}:v${s.version}:${s.chunk_index}`;
    return {
      id: chunkId,
      label: s.label,
      type: s.label.startsWith('K') ? 'core' : 'user_document',
      documentId: s.doc_id,
      documentTitle: `${s.source} (v${s.version})`,
      excerpt: '',
      trustLevel: 0,
      chunkId,
    };
  });
  return { id: `msg_${now.getTime()}`, role: 'assistant', content: res.answer, timestamp: now.toISOString(), citations };
}
