import { request } from './http';

export interface ChatReplyOut {
  session_id: string;
  reply: string;
}

export interface ChatRequest {
  message: string;
  session_id: string | null;
}

export const postChat = (body: ChatRequest) =>
  request<ChatReplyOut>('/chat', { method: 'POST', body: JSON.stringify(body) });
