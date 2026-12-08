import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { Citation } from '@/types';
import styles from './CitationPopover.module.css';

interface CitationPopoverProps {
  isOpen: boolean;
  onClose: () => void;
  citation: Citation;
  anchorEl: HTMLElement | null;
}

const SOURCE_LABELS: Record<string, string> = {
  core: 'Core Knowledge',
  user_document: 'User Document',
  web: 'Web Source',
};

function getTrustClass(level: number): string {
  if (level >= 4) return styles.trustHigh;
  if (level >= 3) return styles.trustMedium;
  return styles.trustLow;
}

export default function CitationPopover({ isOpen, onClose, citation, anchorEl }: CitationPopoverProps) {
  const popoverRef = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number; arrowDir: 'up' | 'down' }>({ top: 0, left: 0, arrowDir: 'up' });

  useEffect(() => {
    if (!isOpen || !anchorEl) return;
    const rect = anchorEl.getBoundingClientRect();
    const popoverHeight = 220;
    const spaceBelow = window.innerHeight - rect.bottom;
    const arrowDir = spaceBelow > popoverHeight ? 'up' : 'down';
    const top = arrowDir === 'up' ? rect.bottom + 8 : rect.top - popoverHeight - 8;
    const left = Math.max(8, Math.min(rect.left + rect.width / 2 - 180, window.innerWidth - 368));
    setPos({ top, left, arrowDir });
  }, [isOpen, anchorEl]);

  useEffect(() => {
    if (!isOpen) return;
    const handler = (e: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node) && anchorEl && !anchorEl.contains(e.target as Node)) {
        onClose();
      }
    };
    const keyHandler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('mousedown', handler);
    document.addEventListener('keydown', keyHandler);
    return () => {
      document.removeEventListener('mousedown', handler);
      document.removeEventListener('keydown', keyHandler);
    };
  }, [isOpen, onClose, anchorEl]);

  if (!isOpen || !anchorEl) return null;

  const sourceClass = citation.type === 'core' ? styles.core : citation.type === 'user_document' ? styles.user : styles.web;

  return createPortal(
    <div
      ref={popoverRef}
      className={styles.popover}
      style={{ top: pos.top, left: pos.left }}
    >
      <div className={`${styles.arrow} ${pos.arrowDir === 'up' ? styles.arrowUp : styles.arrowDown}`} />
      <div className={styles.excerpt}>{citation.excerpt}</div>
      <div className={styles.docTitle}>{citation.documentTitle}</div>
      <div className={styles.meta}>
        <span className={`${styles.sourceBadge} ${sourceClass}`}>
          {SOURCE_LABELS[citation.type] || citation.type}
        </span>
        <span className={`${styles.trustBadge} ${getTrustClass(citation.trustLevel)}`}>
          Trust {citation.trustLevel}/5
        </span>
      </div>
      <a className={styles.link} href="/documents">
        View in Document Browser {'→'}
      </a>
    </div>,
    document.body
  );
}
