import { useState, useRef, useCallback, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { KnowledgeDocument } from '@/types';
import styles from './SuggestedReadsCarousel.module.css';

interface SuggestedReadsCarouselProps {
  documents: KnowledgeDocument[];
}

const CARD_GRADIENTS = [
  'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
  'linear-gradient(135deg, #f093fb 0%, #f5576c 100%)',
  'linear-gradient(135deg, #4facfe 0%, #00f2fe 100%)',
  'linear-gradient(135deg, #43e97b 0%, #38f9d7 100%)',
  'linear-gradient(135deg, #fa709a 0%, #fee140 100%)',
  'linear-gradient(135deg, #a18cd1 0%, #fbc2eb 100%)',
  'linear-gradient(135deg, #fccb90 0%, #d57eeb 100%)',
  'linear-gradient(135deg, #e0c3fc 0%, #8ec5fc 100%)',
  'linear-gradient(135deg, #f5576c 0%, #ff9a9e 100%)',
  'linear-gradient(135deg, #667eea 0%, #4facfe 100%)',
];

const AUTO_PLAY_INTERVAL = 6000;
const DRAG_THRESHOLD = 80;
const VELOCITY_THRESHOLD = 500;

function getPositionStyle(offset: number, dragPx: number, isDragging: boolean) {
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  if (reducedMotion) {
    const opacity = offset === 0 ? 1 : offset === -1 || offset === 1 ? 0.4 : 0.1;
    return { opacity, transform: 'none', zIndex: 5 - Math.abs(offset) };
  }

  const dragFraction = isDragging ? dragPx / 400 : 0;
  const effectiveOffset = offset - dragFraction;
  const absOff = Math.abs(effectiveOffset);

  let tx: number, tz: number, scale: number, opacity: number, zIndex: number;

  if (absOff <= 0.01) {
    tx = 0; tz = 0; scale = 1; opacity = 1; zIndex = 5;
  } else if (absOff <= 1) {
    const sign = effectiveOffset > 0 ? 1 : -1;
    tx = sign * absOff * 40;
    tz = -absOff * 120;
    scale = 1 - absOff * 0.35;
    opacity = 1 - absOff * 0.15;
    zIndex = 4;
  } else if (absOff <= 2) {
    const sign = effectiveOffset > 0 ? 1 : -1;
    const t = absOff - 1;
    tx = sign * (40 + t * 32);
    tz = -(120 + t * 120);
    scale = 0.65 - t * 0.2;
    opacity = 0.85 - t * 0.3;
    zIndex = 3;
  } else {
    opacity = 0;
    scale = 0.3;
    tx = effectiveOffset > 0 ? 100 : -100;
    tz = -360;
    zIndex = 1;
  }

  return {
    transform: `translateX(${tx}%) translateZ(${tz}px) scale(${scale})`,
    opacity,
    zIndex,
  };
}

function estimateReadTime(doc: KnowledgeDocument): string {
  const words = doc.chunks.reduce((sum, c) => sum + c.content.split(/\s+/).length, 0);
  const mins = Math.max(1, Math.round(words / 200));
  return `${mins} min read`;
}

export function SuggestedReadsCarousel({ documents }: SuggestedReadsCarouselProps) {
  const navigate = useNavigate();
  const [activeIndex, setActiveIndex] = useState(0);
  const [isDragging, setIsDragging] = useState(false);
  const [dragDelta, setDragDelta] = useState(0);
  const [detailVisible, setDetailVisible] = useState(true);
  const [isPaused, setIsPaused] = useState(false);

  const dragStartRef = useRef({ x: 0, time: 0 });
  const containerRef = useRef<HTMLDivElement>(null);
  const autoPlayRef = useRef<ReturnType<typeof setInterval>>();

  const total = documents.length;

  const advance = useCallback((dir: 1 | -1) => {
    setDetailVisible(false);
    setTimeout(() => {
      setActiveIndex((prev) => (prev + dir + total) % total);
      setTimeout(() => setDetailVisible(true), 150);
    }, 150);
  }, [total]);

  // Auto-play
  useEffect(() => {
    if (isPaused || total <= 1) return;
    autoPlayRef.current = setInterval(() => advance(1), AUTO_PLAY_INTERVAL);
    return () => clearInterval(autoPlayRef.current);
  }, [isPaused, advance, total]);

  // Keyboard
  const handleKeyDown = useCallback((e: React.KeyboardEvent) => {
    if (e.key === 'ArrowLeft') { e.preventDefault(); advance(-1); }
    if (e.key === 'ArrowRight') { e.preventDefault(); advance(1); }
  }, [advance]);

  // Pointer events for drag
  const handlePointerDown = useCallback((e: React.PointerEvent) => {
    if (e.button !== 0) return;
    setIsDragging(true);
    setDragDelta(0);
    dragStartRef.current = { x: e.clientX, time: Date.now() };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  }, []);

  const handlePointerMove = useCallback((e: React.PointerEvent) => {
    if (!isDragging) return;
    setDragDelta(e.clientX - dragStartRef.current.x);
  }, [isDragging]);

  const handlePointerUp = useCallback((e: React.PointerEvent) => {
    if (!isDragging) return;
    setIsDragging(false);
    const dx = e.clientX - dragStartRef.current.x;
    const dt = (Date.now() - dragStartRef.current.time) / 1000;
    const velocity = Math.abs(dx) / Math.max(dt, 0.01);

    if (Math.abs(dx) >= DRAG_THRESHOLD || velocity > VELOCITY_THRESHOLD) {
      advance(dx < 0 ? 1 : -1);
    }
    setDragDelta(0);
  }, [isDragging, advance]);

  const activeDoc = documents[activeIndex];
  if (!activeDoc) return null;

  // Show items within range [-2, +2] of active
  const visibleOffsets = [-2, -1, 0, 1, 2];

  return (
    <section
      className={styles.section}
      onMouseEnter={() => setIsPaused(true)}
      onMouseLeave={() => setIsPaused(false)}
      onFocus={() => setIsPaused(true)}
      onBlur={() => setIsPaused(false)}
    >
      <div className={styles.watermark}>KB</div>

      <div className={styles.header}>
        <h2 className={styles.title}>Suggested Reads</h2>
        <button className={styles.viewAll} onClick={() => navigate('/documents')}>
          View All
        </button>
      </div>

      <div
        className={styles.carouselArea}
        ref={containerRef}
        tabIndex={0}
        role="region"
        aria-label="Suggested reads carousel"
        aria-roledescription="carousel"
        onKeyDown={handleKeyDown}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={() => { setIsDragging(false); setDragDelta(0); }}
      >
        <div className={styles.carouselTrack}>
          {visibleOffsets.map((offset) => {
            const idx = (activeIndex + offset + total) % total;
            const doc = documents[idx];
            const posStyle = getPositionStyle(offset, dragDelta, isDragging);
            const gradientIndex = idx % CARD_GRADIENTS.length;

            return (
              <div
                key={doc.id}
                className={`${styles.carouselItem} ${isDragging ? styles.carouselItemDragging : ''}`}
                style={posStyle}
                aria-hidden={offset !== 0}
              >
                <div className={styles.cardInner}>
                  <div className={styles.cardGradient} style={{ background: CARD_GRADIENTS[gradientIndex] }} />
                  <span className={styles.cardWatermark}>{doc.title.charAt(0)}</span>
                  <div className={styles.cardOverlay} />
                  <div className={styles.cardContent}>
                    <h3 className={styles.cardTitle}>{doc.title}</h3>
                    {doc.trustLevel < 4 && (
                      <span className={styles.cardBadge}>Trust: {doc.trustLevel}/5</span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        <div className={`${styles.detailPanel} ${detailVisible ? '' : styles.detailPanelHidden}`}>
          <h3 className={styles.detailTitle}>{activeDoc.title}</h3>
          <p className={styles.detailSummary}>
            {activeDoc.summary || activeDoc.chunks[0]?.content.slice(0, 200) + '...'}
          </p>
          <div className={styles.detailMeta}>
            <span>{activeDoc.format}</span>
            <span className={`${styles.trustBadge} ${activeDoc.trustLevel >= 4 ? styles.trustHigh : styles.trustLow}`}>
              Trust {activeDoc.trustLevel}/5
            </span>
            <span>{estimateReadTime(activeDoc)}</span>
          </div>
          <button className={styles.ctaButton} onClick={() => navigate('/documents')}>
            Read Article &rarr;
          </button>
        </div>
      </div>

      <div className={styles.progress}>
        <span className={styles.progressText}>
          {String(activeIndex + 1).padStart(2, '0')}
        </span>
        <div className={styles.progressBar}>
          <div
            className={styles.progressFill}
            style={{ width: `${((activeIndex + 1) / total) * 100}%` }}
          />
        </div>
        <span className={styles.progressText}>
          {String(total).padStart(2, '0')}
        </span>
      </div>
    </section>
  );
}
