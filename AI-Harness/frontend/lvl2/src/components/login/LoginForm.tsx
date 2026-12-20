import { FormEvent, useRef, useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { OwlMascot } from './OwlMascot';
import { BeamState } from './FlashlightBeam';
import iconEye from '../../assets/images/login/icon-eye.svg';
import iconArrow from '../../assets/images/login/icon-arrow.svg';
import styles from '../../pages/LoginPage.module.css';

interface LoginFormProps {
  nightMode: boolean;
  onToggleNight: () => void;
  eyeRef: React.Ref<HTMLButtonElement>;
  passwordInputRef: React.Ref<HTMLInputElement>;
  beamStateRef: React.MutableRefObject<BeamState | null>;
  onLoginSuccess: () => void;
  password: string;
  onPasswordChange: (val: string) => void;
}

export function LoginForm({
  nightMode,
  onToggleNight,
  eyeRef,
  passwordInputRef,
  beamStateRef,
  onLoginSuccess,
  password,
  onPasswordChange,
}: LoginFormProps) {
  const { login } = useAuth();
  const [userId, setUserId] = useState('');
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const userIdFieldRef = useRef<HTMLDivElement>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setStatus('');
    const failure = await login(userId);
    if (failure) {
      setError(failure);
    } else {
      onLoginSuccess();
    }
  };

  return (
    <section className={styles.formPanel}>
      <form className={styles.loginForm} onSubmit={handleSubmit}>
        <h1 className={styles.title}>Sign in</h1>

        <div className={styles.field} ref={userIdFieldRef}>
          <label className={styles.srOnly} htmlFor="userId">User ID</label>
          <input
            id="userId"
            name="userId"
            type="text"
            placeholder="User ID"
            autoComplete="username"
            required
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            className={styles.fieldInput}
          />
          <OwlMascot active={nightMode} beamStateRef={beamStateRef} emailFieldRef={userIdFieldRef} />
        </div>

        <div className={`${styles.field} ${styles.passwordField}`}>
          <label className={styles.srOnly} htmlFor="password">Password</label>
          <input
            ref={passwordInputRef}
            id="password"
            name="password"
            type="password"
            placeholder="Password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => onPasswordChange(e.target.value)}
            className={styles.fieldInput}
            style={nightMode ? { color: 'transparent', WebkitTextFillColor: 'transparent', caretColor: '#e5f7f5' } : undefined}
          />
          <button
            ref={eyeRef}
            className={styles.eye}
            type="button"
            aria-label={nightMode ? 'Turn off flashlight' : 'Show password with flashlight'}
            aria-pressed={nightMode}
            aria-controls="password"
            onClick={onToggleNight}
          >
            <img src={iconEye} alt="" width={18} height={18} style={{ opacity: nightMode ? 0 : 1, transition: 'opacity 700ms ease' }} />
          </button>
        </div>

        <p className={styles.status}>Not checked yet: sign-in uses the user id only.</p>

        <button
          className={styles.textAction}
          type="button"
          style={{ display: 'block', marginLeft: 'auto', marginBottom: 24 }}
          onClick={() => setStatus('Password reset is not configured.')}
        >
          Forgot password?
        </button>

        <button className={styles.submit} type="submit">
          Sign in <img src={iconArrow} alt="" width={17} height={17} />
        </button>

        <p className={styles.signupRow}>
          Don't have an account?{' '}
          <button className={styles.textAction} type="button" onClick={() => setStatus('Registration is not configured.')}>
            Sign up
          </button>
        </p>

        {(status || error) && (
          <p className={styles.status} role="status" aria-live="polite" style={error ? { color: 'var(--color-error)' } : undefined}>
            {error || status}
          </p>
        )}
      </form>
    </section>
  );
}
