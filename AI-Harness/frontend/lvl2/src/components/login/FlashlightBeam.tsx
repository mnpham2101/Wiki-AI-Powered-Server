import { RefObject, useCallback, useEffect, useRef } from 'react';

function clamp(value: number, min: number, max: number) {
  return Math.max(min, Math.min(max, value));
}

export interface BeamState {
  originX: number;
  originY: number;
  unitX: number;
  unitY: number;
  beamLength: number;
  beamHeight: number;
  angleDeg: number;
}

export function getLightLevel(
  x: number,
  y: number,
  beam: BeamState
): number {
  const { originX, originY, unitX, unitY, beamLength, beamHeight } = beam;
  const offsetX = x - originX;
  const offsetY = y - originY;
  const along = offsetX * unitX + offsetY * unitY;
  const sideways = Math.abs(-offsetX * unitY + offsetY * unitX);
  const halfBeam = beamHeight * (0.01 + 0.49 * Math.max(0, along) / beamLength);
  const edgeFade = clamp((halfBeam - sideways + 4) / 16, 0, 1);
  const tail = clamp((along / beamLength - 0.55) / 0.41, 0, 1);
  const endFade = 1 - tail * tail * (3 - 2 * tail);
  return along >= 0 ? edgeFade * endFade : 0;
}

export function computeBeam(
  eyeX: number,
  eyeY: number,
  pointerX: number,
  pointerY: number
): BeamState {
  const pointerDistance = Math.hypot(pointerX - eyeX, pointerY - eyeY);
  let angleRad = Math.atan2(pointerY - eyeY, pointerX - eyeX);
  if (pointerDistance <= 24) {
    angleRad = Math.PI;
  }
  const angleDeg = angleRad * 180 / Math.PI;
  const unitX = Math.cos(angleRad);
  const unitY = Math.sin(angleRad);
  const originX = eyeX + unitX * 13;
  const originY = eyeY + unitY * 13;
  const beamLength = clamp(pointerDistance * 1.65, 160, 1600);
  const beamHeight = beamLength * 0.38;
  return { originX, originY, unitX, unitY, beamLength, beamHeight, angleDeg };
}

interface FlashlightBeamProps {
  active: boolean;
  eyeRef: RefObject<HTMLElement | null>;
  beamStateRef: React.MutableRefObject<BeamState | null>;
  pointerRef: React.MutableRefObject<{ x: number; y: number }>;
}

export function FlashlightBeam({ active, eyeRef, beamStateRef, pointerRef }: FlashlightBeamProps) {
  const beamRef = useRef<HTMLDivElement>(null);
  const flashlightRef = useRef<HTMLDivElement>(null);

  const update = useCallback(() => {
    if (!active || !eyeRef.current || !beamRef.current || !flashlightRef.current) return;
    const eyeRect = eyeRef.current.getBoundingClientRect();
    const eyeX = eyeRect.left + eyeRect.width / 2;
    const eyeY = eyeRect.top + eyeRect.height / 2;
    const beam = computeBeam(eyeX, eyeY, pointerRef.current.x, pointerRef.current.y);
    beamStateRef.current = beam;

    const el = beamRef.current;
    el.style.left = `${beam.originX}px`;
    el.style.top = `${beam.originY - beam.beamHeight / 2}px`;
    el.style.width = `${beam.beamLength}px`;
    el.style.height = `${beam.beamHeight}px`;
    el.style.transform = `rotate(${beam.angleDeg}deg)`;

    const fl = flashlightRef.current;
    fl.style.left = `${eyeX - 17}px`;
    fl.style.top = `${eyeY - 17}px`;
    fl.style.transform = `rotate(${beam.angleDeg}deg)`;
  }, [active, eyeRef, beamStateRef, pointerRef]);

  useEffect(() => {
    if (!active) return;
    update();
  }, [active, update]);

  // Expose update for external calling
  useEffect(() => {
    (window as any).__updateFlashlight = update;
    return () => { delete (window as any).__updateFlashlight; };
  }, [update]);

  return (
    <>
      <div
        ref={beamRef}
        className="flash-beam"
        aria-hidden="true"
        style={{
          position: 'fixed',
          zIndex: 5,
          pointerEvents: 'none',
          filter: 'blur(12px)',
          transformOrigin: '0 50%',
          opacity: active ? 1 : 0,
          visibility: active ? 'visible' : 'hidden',
          transition: 'opacity 700ms ease, visibility 0s linear 700ms',
          ...(active && { transitionDelay: '0s' }),
        }}
      >
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background: 'linear-gradient(90deg, rgb(255 224 156 / 75.4%) 0%, rgb(255 219 145 / 55.9%) 16%, rgb(255 214 140 / 32.5%) 35%, rgb(255 207 130 / 14.3%) 55%, rgb(255 202 124 / 3.9%) 75%, rgb(255 202 124 / 0%) 96%, transparent 100%)',
            clipPath: 'polygon(0 49%, 100% 0, 100% 100%, 0 51%)',
          }}
        />
      </div>
      <div
        ref={flashlightRef}
        aria-hidden="true"
        style={{
          position: 'fixed',
          zIndex: 7,
          display: 'grid',
          width: 34,
          height: 34,
          placeItems: 'center',
          pointerEvents: 'none',
          filter: 'drop-shadow(0 0 8px rgb(255 246 157 / 80%))',
          transformOrigin: 'center',
          opacity: active ? 1 : 0,
          visibility: active ? 'visible' : 'hidden',
          transition: 'opacity 700ms ease, visibility 0s linear 700ms',
          ...(active && { transitionDelay: '0s' }),
        }}
      >
        <img src={new URL('../../assets/images/login/flashlight.svg', import.meta.url).href} alt="" width={33} height={33} />
      </div>
    </>
  );
}
