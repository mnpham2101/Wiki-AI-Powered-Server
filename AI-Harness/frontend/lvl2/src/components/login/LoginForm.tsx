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
  const [email, setEmail] = useState('');
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const emailFieldRef = useRef<HTMLDivElement>(null);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setStatus('');
    const user = login(email, password);
    if (user) {
      onLoginSuccess();
    } else {
      setError('Invalid email or password.');
    }
  };

  return (
    <section className={styles.formPanel}>
      <form className={styles.loginForm} onSubmit={handleSubmit}>
        <h1 className={styles.title}>Sign in</h1>

        <div className={styles.field} ref={emailFieldRef}>
          <label className={styles.srOnly} htmlFor="email">Email</label>
          <input
            id="email"
            name="email"
            type="email"
            placeholder="Email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className={styles.fieldInput}
          />
          <OwlMascot active={nightMode} beamStateRef={beamStateRef} emailFieldRef={emailFieldRef} />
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
            required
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
