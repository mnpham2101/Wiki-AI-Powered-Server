import { request, requestRaw } from './http';

export interface CurationOut {
  doc_id: string;
  owner_id: string;
  filename: string;
  version: number;
  core_version: string;
  core_filename: string;
  status: 'pending' | 'accepted' | 'rejected';
  reviewer_id: string | null;
  reason: string | null;
  core_path: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export const requestCuration = (docId: string, coreVersion?: string) =>
  request<CurationOut>(`/files/${docId}/curation`, {
    method: 'POST',
    ...(coreVersion ? { body: JSON.stringify({ core_version: coreVersion }) } : {}),
  });
export const listPendingCuration = () => request<CurationOut[]>('/curation');
export const getCurationBlob = async (docId: string): Promise<Blob> =>
  (await requestRaw(`/curation/${docId}/content`)).blob();
export const acceptCuration = (docId: string, reason: string) =>
  request<CurationOut>(`/curation/${docId}/accept`, { method: 'POST', body: JSON.stringify({ reason }) });
export const rejectCuration = (docId: string, reason: string) =>
  request<CurationOut>(`/curation/${docId}/reject`, { method: 'POST', body: JSON.stringify({ reason }) });
