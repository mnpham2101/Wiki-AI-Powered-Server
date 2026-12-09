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
const TRANSITION_DURATION = 500;

interface StackPosition {
  x: string;
  y: string;
  z: number;
  scale: number;
  opacity: number;
  zIndex: number;
}

// Fan cascade: front card at left, cards fan out to the right and slightly up
const STACK_POSITIONS: StackPosition[] = [
  { x: '0%',   y: '0%',   z: 0,    scale: 1.00, opacity: 1.00, zIndex: 50 },
  { x: '14%',  y: '-6%',  z: -60,  scale: 0.92, opacity: 0.92, zIndex: 40 },
  { x: '28%',  y: '-12%', z: -120, scale: 0.84, opacity: 0.80, zIndex: 30 },
  { x: '42%',  y: '-18%', z: -180, scale: 0.76, opacity: 0.65, zIndex: 20 },
  { x: '56%',  y: '-24%', z: -240, scale: 0.68, opacity: 0.45, zIndex: 10 },
];

type AnimPhase = 'idle' | 'exiting';

export function CascadeView({ documents, onSelect }: CascadeViewProps) {
  const [frontIndex, setFrontIndex] = useState(0);
  const [, setAnimPhase] = useState<AnimPhase>('idle');
  const [exitingDocId, setExitingDocId] = useState<string | null>(null);
  const [enteringDocId, setEnteringDocId] = useState<string | null>(null);
  const hovered = useRef(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const animLock = useRef(false);

  const docCount = documents.length;
  const visibleCount = Math.min(VISIBLE_COUNT, docCount);

  // Get the doc at a given stack position offset from frontIndex
  const getDocAt = useCallback((offset: number) => {
    return documents[(frontIndex + offset) % docCount];
  }, [documents, frontIndex, docCount]);

  const advance = useCallback(() => {
    if (docCount <= 1 || animLock.current) return;
    animLock.current = true;

    const currentFront = documents[frontIndex];
    const nextEntering = documents[(frontIndex + visibleCount) % docCount];

    setAnimPhase('exiting');
    setExitingDocId(currentFront.id);
    setEnteringDocId(nextEntering?.id ?? null);

    setTimeout(() => {
      // Now increment frontIndex — all stable-keyed cards transition to new positions
      setFrontIndex((prev) => (prev + 1) % docCount);
      setAnimPhase('idle');
      setExitingDocId(null);

      setTimeout(() => {
        setEnteringDocId(null);
        animLock.current = false;
      }, TRANSITION_DURATION);
    }, TRANSITION_DURATION);
  }, [documents, frontIndex, docCount, visibleCount]);

  const goTo = useCallback((targetIndex: number) => {
    if (targetIndex === frontIndex || animLock.current) return;
    setFrontIndex(targetIndex);
  }, [frontIndex]);

  // Auto-cycle
  useEffect(() => {
    if (docCount <= 1) return;

    const schedule = () => {
      timerRef.current = setTimeout(() => {
        if (!hovered.current) {
          advance();
        }
        schedule();
      }, CYCLE_INTERVAL);
    };

    schedule();
    return () => { if (timerRef.current) clearTimeout(timerRef.current); };
  }, [advance, docCount]);

  const handleMouseEnter = () => {
    hovered.current = true;
    if (timerRef.current) clearTimeout(timerRef.current);
  };

  const handleMouseLeave = () => {
    hovered.current = false;
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => {
      if (!hovered.current) advance();
    }, 1500);
  };

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    if (animLock.current) return;
    const dir = e.deltaY > 0 ? 1 : -1;
    setFrontIndex((prev) => (prev + dir + docCount) % docCount);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
      e.preventDefault();
      if (!animLock.current) setFrontIndex((prev) => (prev + 1) % docCount);
    } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!animLock.current) setFrontIndex((prev) => (prev - 1 + docCount) % docCount);
    }
  };

  if (documents.length === 0) {
    return (
      <div className={styles.empty}>No documents found.</div>
    );
  }

  // Build the visible card list — STABLE KEYS by doc.id
  const visibleCards = Array.from({ length: visibleCount }, (_, stackPos) => {
    const doc = getDocAt(stackPos);
    const pos = STACK_POSITIONS[stackPos];
    const isExiting = doc.id === exitingDocId;
    const isEntering = doc.id === enteringDocId;

    const style: React.CSSProperties = isExiting
      ? {
          position: 'absolute',
          top: 0,
          left: 0,
          width: '100%',
          transform: `translateX(-40%) translateY(10%) scale(0.85)`,
          opacity: 0,
          zIndex: 60,
          transition: `transform ${TRANSITION_DURATION}ms cubic-bezier(0.4,0,0.2,1), opacity ${TRANSITION_DURATION}ms cubic-bezier(0.4,0,0.2,1)`,
        }
      : {
          position: 'absolute',
          top: 0,
          left: 0,
          width: '100%',
          transform: `translateX(${pos.x}) translateY(${pos.y}) translateZ(${pos.z}px) scale(${pos.scale})`,
          opacity: pos.opacity,
          zIndex: pos.zIndex,
          transition: `transform ${TRANSITION_DURATION}ms cubic-bezier(0.4,0,0.2,1), opacity ${TRANSITION_DURATION}ms cubic-bezier(0.4,0,0.2,1)`,
        };

    return (
      <div
        key={doc.id}
        className={`${styles.cascadeCard} ${isEntering ? styles.entering : ''}`}
        style={style}
        onClick={() => {
          if (stackPos === 0) {
            onSelect(doc);
          } else {
            goTo((frontIndex + stackPos) % docCount);
          }
        }}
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

  return (
    <div
      className={styles.container}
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
