import { request, requestRaw } from './http';

export interface DocumentOut {
  doc_id: string;
  owner_id: string;
  filename: string;
  version: number;
  doc_version: string | null;
  size_bytes: number;
  status: 'uploaded' | 'embedded' | 'failed';
  path: string;
  created_at: string;
  updated_at: string;
}

function asForm(file: File): FormData {
  const form = new FormData();
  form.append('file', file);
  return form;
}

export const listFiles = () => request<DocumentOut[]>('/files');
export const getFile = (docId: string) => request<DocumentOut>(`/files/${docId}`);
export const uploadFile = (file: File) => request<DocumentOut>('/files', { method: 'POST', body: asForm(file) });
export const replaceFile = (docId: string, file: File) =>
  request<DocumentOut>(`/files/${docId}`, { method: 'PUT', body: asForm(file) });
export const deleteFile = (docId: string) => request<void>(`/files/${docId}`, { method: 'DELETE' });
export interface ApproveEmbeddingOut { doc_id: string; version: number; status: 'embedded'; chunk_count: number }

export const approveEmbedding = (docId: string) =>
  request<ApproveEmbeddingOut>(`/files/${docId}/approve-embedding`, { method: 'POST' });
export async function getFileText(docId: string): Promise<string> {
  return (await requestRaw(`/files/${docId}/content`)).text();
}
