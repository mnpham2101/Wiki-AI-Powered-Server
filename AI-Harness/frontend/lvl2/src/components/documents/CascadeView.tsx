import { useCallback, useEffect, useRef, useState } from 'react';
import { KnowledgeDocument } from '@/types';
import { DocumentCard } from './DocumentCard';
import styles from './CascadeView.module.css';

interface CascadeViewProps {
  documents: KnowledgeDocument[];
  onSelect: (doc: KnowledgeDocument) => void;
}

const VISIBLE_COUNT = 5;
const CYCLE_INTERVAL = 4000;
const TRANSITION_DURATION = 600;

interface StackPosition {
  translateX: string;
  translateY: string;
  translateZ: number;
  scale: number;
  opacity: number;
  zIndex: number;
}

const STACK_POSITIONS: StackPosition[] = [
  { translateX: '0%', translateY: '0%', translateZ: 0, scale: 1.0, opacity: 1.0, zIndex: 50 },
  { translateX: '12%', translateY: '-8%', translateZ: -80, scale: 0.92, opacity: 0.95, zIndex: 40 },
  { translateX: '24%', translateY: '-16%', translateZ: -160, scale: 0.84, opacity: 0.85, zIndex: 30 },
  { translateX: '36%', translateY: '-24%', translateZ: -240, scale: 0.76, opacity: 0.70, zIndex: 20 },
  { translateX: '48%', translateY: '-32%', translateZ: -320, scale: 0.68, opacity: 0.50, zIndex: 10 },
];

function getCardStyle(pos: StackPosition, exiting = false, entering = false, settling = false): React.CSSProperties {
  if (exiting) {
    return {
      transform: `translateX(-30%) translateZ(0px) rotateY(-5deg) scale(0.9)`,
      opacity: 0,
      zIndex: 60,
      transition: `transform ${TRANSITION_DURATION}ms var(--easing-exit), opacity ${TRANSITION_DURATION}ms var(--easing-exit)`,
      position: 'absolute',
      top: 0,
      left: 0,
      width: '100%',
    };
  }

  if (entering) {
    return {
      transform: `translateX(${pos.translateX}) translateY(${pos.translateY}) translateZ(${pos.translateZ}px) rotateY(-5deg) scale(${pos.scale})`,
      opacity: pos.opacity,
      zIndex: pos.zIndex,
      transition: `transform ${TRANSITION_DURATION}ms var(--easing-enter), opacity ${TRANSITION_DURATION}ms var(--easing-enter)`,
      position: 'absolute',
      top: 0,
      left: 0,
      width: '100%',
    };
  }

  const scale = settling ? 1.015 : pos.scale;

  return {
    transform: `translateX(${pos.translateX}) translateY(${pos.translateY}) translateZ(${pos.translateZ}px) rotateY(-5deg) scale(${scale})`,
    opacity: pos.opacity,
    zIndex: pos.zIndex,
    transition: settling
      ? `transform 200ms ease-out`
      : `transform ${TRANSITION_DURATION}ms var(--easing-default), opacity ${TRANSITION_DURATION}ms var(--easing-default)`,
    position: 'absolute',
    top: 0,
    left: 0,
    width: '100%',
  };
}

export function CascadeView({ documents, onSelect }: CascadeViewProps) {
  const [frontIndex, setFrontIndex] = useState(0);
  const [animState, setAnimState] = useState<'idle' | 'cycling' | 'settling'>('idle');
  const [exitingDocIndex, setExitingDocIndex] = useState<number | null>(null);
  const hovered = useRef(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const wheelDebounce = useRef<ReturnType<typeof setTimeout> | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const docCount = documents.length;
  const visibleCount = Math.min(VISIBLE_COUNT, docCount);

  const getDocIndex = useCallback((stackPos: number) => {
    return (frontIndex + stackPos) % docCount;
  }, [frontIndex, docCount]);

  const advance = useCallback(() => {
    if (docCount <= 1) return;
    setAnimState('cycling');
    setExitingDocIndex(frontIndex);

    setTimeout(() => {
      setAnimState('settling');
      setExitingDocIndex(null);
      setFrontIndex((prev) => (prev + 1) % docCount);
    }, TRANSITION_DURATION);

    setTimeout(() => {
      setAnimState('idle');
    }, TRANSITION_DURATION + 200);
  }, [frontIndex, docCount]);

  const goTo = useCallback((index: number) => {
    if (index === frontIndex || animState !== 'idle') return;
    setFrontIndex(index);
  }, [frontIndex, animState]);

  // Auto-cycle
  useEffect(() => {
    if (docCount <= 1) return;

    const startTimer = () => {
      timerRef.current = setTimeout(() => {
        if (!hovered.current) {
          advance();
          startTimer();
        }
      }, CYCLE_INTERVAL);
    };

    startTimer();
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [advance, docCount]);

  const handleMouseEnter = () => {
    hovered.current = true;
    if (timerRef.current) clearTimeout(timerRef.current);
  };

  const handleMouseLeave = () => {
    hovered.current = false;
    // Resume after 2s
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => {
      if (!hovered.current) advance();
    }, 2000);
  };

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    if (wheelDebounce.current) return;
    wheelDebounce.current = setTimeout(() => {
      wheelDebounce.current = null;
    }, 300);

    if (e.deltaY > 0) {
      setFrontIndex((prev) => (prev + 1) % docCount);
    } else {
      setFrontIndex((prev) => (prev - 1 + docCount) % docCount);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowRight') {
      e.preventDefault();
      setFrontIndex((prev) => (prev + 1) % docCount);
    } else if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') {
      e.preventDefault();
      setFrontIndex((prev) => (prev - 1 + docCount) % docCount);
    }
  };

  const handleCardClick = (stackPos: number, doc: KnowledgeDocument) => {
    if (stackPos === 0) {
      onSelect(doc);
    } else {
      const targetDocIndex = getDocIndex(stackPos);
      setFrontIndex(targetDocIndex);
    }
  };

  if (documents.length === 0) {
    return <div style={{ textAlign: 'center', padding: 'var(--spacing-xl)', color: 'var(--color-text-secondary)' }}>No documents found.</div>;
  }

  const visibleCards = Array.from({ length: visibleCount }, (_, stackPos) => {
    const docIdx = getDocIndex(stackPos);
    const doc = documents[docIdx];
    const pos = STACK_POSITIONS[stackPos];
    const isExiting = animState === 'cycling' && docIdx === exitingDocIndex && stackPos === 0;
    const isSettling = animState === 'settling' && stackPos === 0;

    return (
      <div
        key={`${doc.id}-${stackPos}`}
        className={styles.cascadeCard}
        style={getCardStyle(pos, isExiting, false, isSettling)}
        onClick={() => handleCardClick(stackPos, doc)}
      >
        <div className={styles.cardInner}>
          <DocumentCard
            document={doc}
            variant="compact"
            style={{ border: 'none', boxShadow: 'none', cursor: 'inherit' }}
          />
        </div>
      </div>
    );
  });

  // Show exiting card separately
  if (animState === 'cycling' && exitingDocIndex !== null) {
    const exitDoc = documents[exitingDocIndex];
    visibleCards.unshift(
      <div
        key={`exiting-${exitDoc.id}`}
        className={styles.cascadeCard}
        style={getCardStyle(STACK_POSITIONS[0], true)}
      >
        <div className={styles.cardInner}>
          <DocumentCard document={exitDoc} variant="compact" style={{ border: 'none', boxShadow: 'none' }} />
        </div>
      </div>
    );
  }

  return (
    <div
      className={styles.container}
      ref={containerRef}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      onWheel={handleWheel}
      onKeyDown={handleKeyDown}
      tabIndex={0}
      role="region"
      aria-label="Document cascade viewer"
      aria-roledescription="carousel"
    >
      <div className={styles.stage}>
        {visibleCards}
      </div>
      <div className={styles.dots}>
        {documents.map((doc, i) => (
          <button
            key={doc.id}
            className={`${styles.dot} ${i === frontIndex ? styles.active : ''}`}
            onClick={() => goTo(i)}
            aria-label={`Go to ${doc.title}`}
          />
        ))}
      </div>
    </div>
  );
}
