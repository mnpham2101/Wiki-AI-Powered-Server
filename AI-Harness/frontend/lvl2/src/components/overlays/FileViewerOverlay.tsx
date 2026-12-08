import { useEffect, useRef, useState, useCallback } from 'react';
import styles from './FileViewerOverlay.module.css';

interface FileViewerOverlayProps {
  isOpen: boolean;
  onClose: () => void;
  fileName: string;
  fileType: string;
  content: string;
}

const FILE_TYPE_ICONS: Record<string, string> = {
  pdf: '\u{1F4C4}',
  docx: '\u{1F4C4}',
  txt: '\u{1F4C4}',
  md: '\u{1F4C4}',
  csv: '\u{1F4CA}',
  xlsx: '\u{1F4CA}',
  json: '\u{1F4BB}',
  js: '\u{1F4BB}',
  ts: '\u{1F4BB}',
  py: '\u{1F4BB}',
  html: '\u{1F4BB}',
  css: '\u{1F4BB}',
};

const CODE_EXTENSIONS = ['json', 'js', 'ts', 'py', 'html', 'css', 'xml', 'yaml', 'yml', 'sh', 'md'];

export default function FileViewerOverlay({ isOpen, onClose, fileName, fileType, content }: FileViewerOverlayProps) {
  const [visible, setVisible] = useState(false);
  const [closing, setClosing] = useState(false);
  const [showScrollTop, setShowScrollTop] = useState(false);
  const [copiedTooltip, setCopiedTooltip] = useState(false);
  const contentRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (isOpen) {
      requestAnimationFrame(() => setVisible(true));
      setClosing(false);
    }
  }, [isOpen]);

  const handleClose = useCallback(() => {
    setClosing(true);
    setVisible(false);
    setTimeout(onClose, 300);
  }, [onClose]);

  useEffect(() => {
    if (!isOpen) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') handleClose();
    };
    document.addEventListener('keydown', handler);
    return () => document.removeEventListener('keydown', handler);
  }, [isOpen, handleClose]);

  const handleScroll = () => {
    if (contentRef.current) {
      setShowScrollTop(contentRef.current.scrollTop > window.innerHeight);
    }
  };

  const scrollToTop = () => {
    contentRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleDownload = () => {
    const blob = new Blob([content], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = fileName;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleCopy = async () => {
    await navigator.clipboard.writeText(content);
    setCopiedTooltip(true);
    setTimeout(() => setCopiedTooltip(false), 1500);
  };

  if (!isOpen && !closing) return null;

  const icon = FILE_TYPE_ICONS[fileType.toLowerCase()] || '\u{1F4C4}';
  const isCode = CODE_EXTENSIONS.includes(fileType.toLowerCase());

  const classNames = [
    styles.overlay,
    visible && !closing ? styles.visible : '',
    closing ? styles.closing : '',
  ].filter(Boolean).join(' ');

  return (
    <div className={classNames} onClick={handleClose}>
      <div onClick={(e) => e.stopPropagation()}>
        <div className={styles.topBar}>
          <span className={styles.fileIcon}>{icon}</span>
          <span className={styles.fileName}>{fileName}</span>
          <div className={styles.spacer} />
          <button className={styles.toolButton} onClick={handleDownload} title="Download">
            {'⬇'}
          </button>
          <button className={styles.toolButton} onClick={handleCopy} title="Copy to clipboard">
            {'\u{1F4CB}'}
            {copiedTooltip && <span className={styles.tooltip}>Copied!</span>}
          </button>
          <button className={styles.toolButton} onClick={handleClose} title="Close">
            {'✕'}
          </button>
        </div>
        <div className={styles.contentArea} ref={contentRef} onScroll={handleScroll}>
          <div className={isCode ? styles.contentCode : styles.contentText}>
            {content}
          </div>
        </div>
      </div>
      {showScrollTop && (
        <button className={styles.scrollToTop} onClick={scrollToTop} title="Scroll to top">
          {'↑'}
        </button>
      )}
    </div>
  );
}
