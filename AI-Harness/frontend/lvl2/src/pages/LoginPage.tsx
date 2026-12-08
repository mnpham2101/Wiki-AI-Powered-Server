import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BrandGradientBar } from '../components/common/BrandGradientBar';
import { ScenePanel } from '../components/login/ScenePanel';
import { LoginForm } from '../components/login/LoginForm';
import { FlashlightBeam, computeBeam, BeamState } from '../components/login/FlashlightBeam';
import { PasswordReveal } from '../components/login/PasswordReveal';

import bgDay from '../assets/images/login/background-day.svg';
import bgNight from '../assets/images/login/background-night.svg';

import styles from './LoginPage.module.css';

export function LoginPage() {
  const navigate = useNavigate();
  const [nightMode, setNightMode] = useState(false);
  const [password, setPassword] = useState('');
  const [fadeOut, setFadeOut] = useState(false);

  const eyeRef = useRef<HTMLButtonElement>(null);
  const passwordInputRef = useRef<HTMLInputElement>(null);
  const pointerRef = useRef({ x: 0, y: 0 });
  const beamStateRef = useRef<BeamState | null>(null);

  // Toggle body.night class
  useEffect(() => {
    document.body.classList.toggle('night', nightMode);
    if (nightMode && passwordInputRef.current) {
      // Initialize beam pointing left
      const fieldRect = passwordInputRef.current.getBoundingClientRect();
      pointerRef.current = { x: fieldRect.left, y: fieldRect.top + fieldRect.height / 2 };
      // Compute initial beam
      if (eyeRef.current) {
        const eyeRect = eyeRef.current.getBoundingClientRect();
        beamStateRef.current = computeBeam(
          eyeRect.left + eyeRect.width / 2,
          eyeRect.top + eyeRect.height / 2,
          pointerRef.current.x,
          pointerRef.current.y
        );
      }
      (window as any).__updateFlashlight?.();
      (window as any).__updatePasswordReveal?.();
      (window as any).__updateOwl?.();
    }
    return () => {
      document.body.classList.remove('night');
    };
  }, [nightMode]);

  // Pointermove handler
  useEffect(() => {
    const onPointerMove = (e: PointerEvent) => {
      if (!nightMode) return;
      pointerRef.current = { x: e.clientX, y: e.clientY };
      requestAnimationFrame(() => {
        (window as any).__updateFlashlight?.();
        (window as any).__updatePasswordReveal?.();
        (window as any).__updateOwl?.();
      });
    };

    const onResize = () => {
      if (!nightMode) return;
      (window as any).__updateFlashlight?.();
      (window as any).__updatePasswordReveal?.();
      (window as any).__updateOwl?.();
    };

    document.addEventListener('pointermove', onPointerMove);
    window.addEventListener('resize', onResize);
    window.addEventListener('scroll', onResize, true);

    return () => {
      document.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('resize', onResize);
      window.removeEventListener('scroll', onResize, true);
    };
  }, [nightMode]);

  // Also update on password input/scroll
  useEffect(() => {
    const input = passwordInputRef.current;
    if (!input) return;

    const onInput = () => {
      if (nightMode) {
        (window as any).__updateFlashlight?.();
        (window as any).__updatePasswordReveal?.();
      }
    };

    input.addEventListener('scroll', onInput);
    return () => input.removeEventListener('scroll', onInput);
  }, [nightMode]);

  const handleToggleNight = useCallback(() => {
    setNightMode((prev) => !prev);
  }, []);

  const handleLoginSuccess = useCallback(() => {
    setFadeOut(true);
    setTimeout(() => {
      navigate('/');
    }, 150);
  }, []);

  return (
    <div className={styles.loginWrapper}>
      <BrandGradientBar />

      {/* Page background landscape */}
      <div className={styles.pageLandscape} aria-hidden="true">
        <img
          className={`${styles.sceneLand} ${styles.sceneDay}`}
          src={bgDay}
          alt=""
          style={{ opacity: nightMode ? 0 : 1 }}
        />
        <img
          className={`${styles.sceneLand} ${styles.sceneNight}`}
          src={bgNight}
          alt=""
          style={{ opacity: nightMode ? 1 : 0 }}
        />
      </div>

      <main
        className={`${styles.loginCard} ${fadeOut ? styles.fadeOut : styles.fadeIn}`}
        aria-labelledby="login-title"
      >
        <ScenePanel nightMode={nightMode} />
        <LoginForm
          nightMode={nightMode}
          onToggleNight={handleToggleNight}
          eyeRef={eyeRef}
          passwordInputRef={passwordInputRef}
          beamStateRef={beamStateRef}
          onLoginSuccess={handleLoginSuccess}
          password={password}
          onPasswordChange={setPassword}
        />
      </main>

      <FlashlightBeam
        active={nightMode}
        eyeRef={eyeRef}
        beamStateRef={beamStateRef}
        pointerRef={pointerRef}
      />

      <PasswordReveal
        active={nightMode}
        password={password}
        inputRef={passwordInputRef}
        beamStateRef={beamStateRef}
      />
    </div>
  );
}
