import { RefObject, useEffect, useRef } from 'react';
import { BeamState, getLightLevel } from './FlashlightBeam';

interface PasswordRevealProps {
  active: boolean;
  password: string;
  inputRef: RefObject<HTMLInputElement | null>;
  beamStateRef: React.MutableRefObject<BeamState | null>;
}

export function PasswordReveal({ active, password, inputRef, beamStateRef }: PasswordRevealProps) {
  const overlayRef = useRef<HTMLDivElement>(null);
  const textRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!active || !inputRef.current || !overlayRef.current) return;
    const fieldRect = inputRef.current.getBoundingClientRect();
    const el = overlayRef.current;
    el.style.left = `${fieldRect.left}px`;
    el.style.top = `${fieldRect.top}px`;
    el.style.width = `${Math.max(0, fieldRect.width - 45)}px`;
    el.style.height = `${fieldRect.height}px`;
  });

  useEffect(() => {
    if (!active || !textRef.current || !inputRef.current) return;
    const scrollLeft = inputRef.current.scrollLeft;
    textRef.current.style.transform = `translateX(${-scrollLeft}px)`;
  });

  // Expose an update function for the pointermove loop
  useEffect(() => {
    (window as any).__updatePasswordReveal = () => {
      if (!active || !textRef.current || !inputRef.current || !overlayRef.current || !beamStateRef.current) return;
      const fieldRect = inputRef.current.getBoundingClientRect();
      const el = overlayRef.current;
      el.style.left = `${fieldRect.left}px`;
      el.style.top = `${fieldRect.top}px`;
      el.style.width = `${Math.max(0, fieldRect.width - 45)}px`;
      el.style.height = `${fieldRect.height}px`;
      textRef.current.style.transform = `translateX(${-inputRef.current.scrollLeft}px)`;

      const beam = beamStateRef.current;
      for (const child of Array.from(textRef.current.children) as HTMLElement[]) {
        const bounds = child.getBoundingClientRect();
        const lit = getLightLevel(
          bounds.left + bounds.width / 2,
          fieldRect.top + fieldRect.height / 2,
          beam
        );
        child.style.setProperty('--lit', String(lit));
      }
    };
    return () => { delete (window as any).__updatePasswordReveal; };
  }, [active, inputRef, beamStateRef]);

  const chars = password.split('');

  return (
    <div
      ref={overlayRef}
      aria-hidden="true"
      style={{
        position: 'fixed',
        zIndex: 6,
        overflow: 'hidden',
        color: '#e9fbf9',
        font: '14px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
        pointerEvents: 'none',
        opacity: active ? 1 : 0,
        visibility: active ? 'visible' : 'hidden',
        transition: 'opacity 700ms ease, visibility 0s linear 700ms',
        ...(active && { transitionDelay: '0s' }),
      }}
    >
      <span
        ref={textRef}
        style={{
          position: 'absolute',
          top: 0,
          left: 17,
          display: 'block',
          height: 52,
          lineHeight: '52px',
          whiteSpace: 'pre',
        }}
      >
        {chars.map((char, i) => (
          <span
            key={i}
            className="reveal-char"
            style={{
              position: 'relative',
              display: 'inline-block',
              width: '1ch',
              height: '100%',
              verticalAlign: 'top',
            } as React.CSSProperties}
          >
            <span
              style={{
                position: 'absolute',
                inset: 0,
                textAlign: 'center',
                transition: 'opacity 90ms linear',
                opacity: 'calc(1 - var(--lit, 0))',
                color: '#f5f8fa',
              }}
            >
              {'•'}
            </span>
            <span
              style={{
                position: 'absolute',
                inset: 0,
                textAlign: 'center',
                transition: 'opacity 90ms linear',
                opacity: 'var(--lit, 0)',
              }}
            >
              {char}
            </span>
          </span>
        ))}
      </span>
    </div>
  );
}
