import { useEffect, useState, useRef, useCallback } from 'react';
import styles from './LightboxOverlay.module.css';

interface LightboxOverlayProps {
  isOpen: boolean;
  onClose: () => void;
  src: string;
  alt: string;
}

export default function LightboxOverlay({ isOpen, onClose, src, alt }: LightboxOverlayProps) {
  const [visible, setVisible] = useState(false);
  const [closing, setClosing] = useState(false);
  const [scale, setScale] = useState(1);
  const [position, setPosition] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragStart = useRef({ x: 0, y: 0 });
  const posStart = useRef({ x: 0, y: 0 });
  const pinchDistRef = useRef(0);

  useEffect(() => {
    if (isOpen) {
      setScale(1);
      setPosition({ x: 0, y: 0 });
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
      if (e.key === '+' || e.key === '=') setScale((s) => Math.min(s * 1.5, 4));
      if (e.key === '-') setScale((s) => Math.max(s / 1.5, 0.25));
    };
    document.addEventListener('keydown', handler);
    return () => document.removeEventListener('keydown', handler);
  }, [isOpen, handleClose]);

  const handleMouseDown = (e: React.MouseEvent) => {
    if (scale <= 1) return;
    setDragging(true);
    dragStart.current = { x: e.clientX, y: e.clientY };
    posStart.current = { ...position };
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!dragging) return;
    setPosition({
      x: posStart.current.x + (e.clientX - dragStart.current.x),
      y: posStart.current.y + (e.clientY - dragStart.current.y),
    });
  };

  const handleMouseUp = () => setDragging(false);

  const handleTouchStart = (e: React.TouchEvent) => {
    if (e.touches.length === 2) {
      const dx = e.touches[0].clientX - e.touches[1].clientX;
      const dy = e.touches[0].clientY - e.touches[1].clientY;
      pinchDistRef.current = Math.hypot(dx, dy);
    }
  };

  const handleTouchMove = (e: React.TouchEvent) => {
    if (e.touches.length === 2) {
      const dx = e.touches[0].clientX - e.touches[1].clientX;
      const dy = e.touches[0].clientY - e.touches[1].clientY;
      const dist = Math.hypot(dx, dy);
      const delta = dist / pinchDistRef.current;
      setScale((s) => Math.min(Math.max(s * delta, 0.25), 4));
      pinchDistRef.current = dist;
    }
  };

  const fitToScreen = () => {
    setScale(1);
    setPosition({ x: 0, y: 0 });
  };

  if (!isOpen && !closing) return null;

  const classNames = [
    styles.backdrop,
    visible && !closing ? styles.visible : '',
    closing ? styles.closing : '',
  ].filter(Boolean).join(' ');

  return (
    <div className={classNames} onClick={handleClose}>
      <div
        className={`${styles.imageContainer} ${dragging ? styles.grabbing : ''}`}
        onClick={(e) => e.stopPropagation()}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={handleMouseUp}
        onTouchStart={handleTouchStart}
        onTouchMove={handleTouchMove}
      >
        <img
          className={styles.image}
          src={src}
          alt={alt}
          draggable={false}
          style={{
            transform: `scale(${scale}) translate(${position.x / scale}px, ${position.y / scale}px)`,
          }}
        />
      </div>
      <div className={styles.controls} onClick={(e) => e.stopPropagation()}>
        <button className={styles.controlButton} onClick={() => setScale((s) => Math.min(s * 1.5, 4))} title="Zoom in">+</button>
        <button className={styles.controlButton} onClick={() => setScale((s) => Math.max(s / 1.5, 0.25))} title="Zoom out">{'−'}</button>
        <button className={styles.controlButton} onClick={fitToScreen} title="Fit to screen">{'⤢'}</button>
        <button className={styles.controlButton} onClick={handleClose} title="Close">{'✕'}</button>
      </div>
    </div>
  );
}
