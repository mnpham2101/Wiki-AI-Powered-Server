import { useEffect, useRef } from 'react';
import { BeamState, getLightLevel } from './FlashlightBeam';

import owlPerch from '../../assets/images/login/owl-perch.svg';
import owlBody from '../../assets/images/login/owl-body.svg';
import owlHead from '../../assets/images/login/owl-head.svg';
import owlEyes from '../../assets/images/login/owl-eyes.svg';
import owlGaze from '../../assets/images/login/owl-gaze.svg';

interface OwlMascotProps {
  active: boolean;
  beamStateRef: React.MutableRefObject<BeamState | null>;
  emailFieldRef: React.RefObject<HTMLDivElement | null>;
}

export function OwlMascot({ active, beamStateRef, emailFieldRef: _emailFieldRef }: OwlMascotProps) {
  const owlRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    (window as any).__updateOwl = () => {
      if (!owlRef.current || !beamStateRef.current) return;
      const beam = beamStateRef.current;
      const owlBounds = owlRef.current.getBoundingClientRect();
      const owlX = owlBounds.left + owlBounds.width / 2;
      const owlY = owlBounds.top + owlBounds.height / 2;
      const owlLight = getLightLevel(owlX, owlY, beam);
      owlRef.current.style.opacity = String(owlLight);

      const distance = Math.max(1, Math.hypot(beam.originX - owlX, beam.originY - (owlBounds.top + owlBounds.height * 0.36)));
      const dx = beam.originX - owlX;
      const dy = beam.originY - (owlBounds.top + owlBounds.height * 0.36);
      const lit = owlLight > 0.08;
      const x = lit ? dx / distance : 0;
      const y = lit ? dy / distance : 0;
      owlRef.current.classList.toggle('is-lit', lit);
      owlRef.current.style.setProperty('--owl-gaze-x', `${x * 3.2}px`);
      owlRef.current.style.setProperty('--owl-gaze-y', `${y * 2.6}px`);
      owlRef.current.style.setProperty('--owl-head-x', `${x * 2}px`);
      owlRef.current.style.setProperty('--owl-head-y', `${y * 1.2}px`);
      owlRef.current.style.setProperty('--owl-tilt', `${x * 9}deg`);
    };
    return () => { delete (window as any).__updateOwl; };
  }, [beamStateRef]);

  useEffect(() => {
    if (!active && owlRef.current) {
      owlRef.current.style.opacity = '0';
      owlRef.current.classList.remove('is-lit');
      owlRef.current.style.setProperty('--owl-gaze-x', '0px');
      owlRef.current.style.setProperty('--owl-gaze-y', '0px');
      owlRef.current.style.setProperty('--owl-head-x', '0px');
      owlRef.current.style.setProperty('--owl-head-y', '0px');
      owlRef.current.style.setProperty('--owl-tilt', '0deg');
    }
  }, [active]);

  return (
    <div
      ref={owlRef}
      className="email-owl"
      aria-hidden="true"
      style={{
        position: 'absolute',
        zIndex: 2,
        left: 12,
        bottom: 'calc(100% - 3.5px)',
        width: '50.4px',
        height: '58.8px',
        opacity: 0,
        pointerEvents: 'none',
        filter: 'drop-shadow(0 2.8px 4.2px rgb(0 0 0 / 30%))',
        transition: 'opacity 220ms ease',
      }}
    >
      <div
        className="owl-art"
        style={{
          position: 'relative',
          width: 96,
          height: 112,
          transform: 'scale(.525)',
          transformOrigin: 'top left',
        }}
      >
        <img src={owlPerch} alt="" style={imgAbsolute} />
        <div className="owl-breath" style={{ ...layerAbsolute, transformOrigin: '48px 96px' }}>
          <img src={owlBody} alt="" style={imgAbsolute} />
          <div
            className="owl-head"
            style={{
              ...layerAbsolute,
              transformOrigin: '48px 48px',
              transform: 'translate(var(--owl-head-x, 0px), var(--owl-head-y, 0px)) rotate(var(--owl-tilt, 0deg))',
              transition: 'transform 420ms cubic-bezier(.2,.8,.2,1)',
            }}
          >
            <img src={owlHead} alt="" style={imgAbsolute} />
            <div className="owl-eyes" style={{ ...layerAbsolute, transformOrigin: '48px 40px' }}>
              <img src={owlEyes} alt="" style={imgAbsolute} />
              <div
                className="owl-gaze"
                style={{
                  ...layerAbsolute,
                  transform: 'translate(var(--owl-gaze-x, 0px), var(--owl-gaze-y, 0px))',
                  transition: 'transform 260ms ease-out',
                }}
              >
                <img src={owlGaze} alt="" style={imgAbsolute} />
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

const imgAbsolute: React.CSSProperties = {
  position: 'absolute',
  inset: 0,
  width: '100%',
  height: '100%',
  display: 'block',
};

const layerAbsolute: React.CSSProperties = {
  position: 'absolute',
  inset: 0,
  width: '100%',
  height: '100%',
};
