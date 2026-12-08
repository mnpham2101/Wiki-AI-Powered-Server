import { createContext, useContext, useState, type ReactNode } from 'react';
import type { Citation } from '@/types';
import FileViewerOverlay from '@/components/overlays/FileViewerOverlay';
import LightboxOverlay from '@/components/overlays/LightboxOverlay';
import CitationPopover from '@/components/overlays/CitationPopover';

interface FileViewerState {
  isOpen: boolean;
  fileName: string;
  fileType: string;
  content: string;
}

interface LightboxState {
  isOpen: boolean;
  src: string;
  alt: string;
}

interface CitationPopoverState {
  isOpen: boolean;
  citation: Citation | null;
  anchorEl: HTMLElement | null;
}

interface OverlayContextValue {
  openFileViewer: (fileName: string, fileType: string, content: string) => void;
  closeFileViewer: () => void;
  openLightbox: (src: string, alt: string) => void;
  closeLightbox: () => void;
  openCitationPopover: (citation: Citation, anchorEl: HTMLElement) => void;
  closeCitationPopover: () => void;
}

const OverlayContext = createContext<OverlayContextValue | null>(null);

const emptyCitation: Citation = { id: '', label: '', type: 'core', documentId: '', documentTitle: '', excerpt: '', trustLevel: 1 };

export function OverlayProvider({ children }: { children: ReactNode }) {
  const [fileViewer, setFileViewer] = useState<FileViewerState>({ isOpen: false, fileName: '', fileType: '', content: '' });
  const [lightbox, setLightbox] = useState<LightboxState>({ isOpen: false, src: '', alt: '' });
  const [citationPopover, setCitationPopover] = useState<CitationPopoverState>({ isOpen: false, citation: null, anchorEl: null });

  const openFileViewer = (fileName: string, fileType: string, content: string) => setFileViewer({ isOpen: true, fileName, fileType, content });
  const closeFileViewer = () => setFileViewer((s) => ({ ...s, isOpen: false }));
  const openLightbox = (src: string, alt: string) => setLightbox({ isOpen: true, src, alt });
  const closeLightbox = () => setLightbox((s) => ({ ...s, isOpen: false }));
  const openCitationPopover = (citation: Citation, anchorEl: HTMLElement) => setCitationPopover({ isOpen: true, citation, anchorEl });
  const closeCitationPopover = () => setCitationPopover((s) => ({ ...s, isOpen: false }));

  return (
    <OverlayContext.Provider value={{ openFileViewer, closeFileViewer, openLightbox, closeLightbox, openCitationPopover, closeCitationPopover }}>
      {children}
      <FileViewerOverlay isOpen={fileViewer.isOpen} onClose={closeFileViewer} fileName={fileViewer.fileName} fileType={fileViewer.fileType} content={fileViewer.content} />
      <LightboxOverlay isOpen={lightbox.isOpen} onClose={closeLightbox} src={lightbox.src} alt={lightbox.alt} />
      <CitationPopover isOpen={citationPopover.isOpen} onClose={closeCitationPopover} citation={citationPopover.citation || emptyCitation} anchorEl={citationPopover.anchorEl} />
    </OverlayContext.Provider>
  );
}

export function useOverlay(): OverlayContextValue {
  const ctx = useContext(OverlayContext);
  if (!ctx) throw new Error('useOverlay must be used within OverlayProvider');
  return ctx;
}
