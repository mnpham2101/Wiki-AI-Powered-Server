import { useState, useRef, useCallback, useEffect, type KeyboardEvent, type ChangeEvent } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { useChat } from '@/context/ChatContext';
import type { ResponseMetadata } from '@/types';
import styles from './PromptPanel.module.css';

type DetailLevel = ResponseMetadata['detailLevel'];

const DETAIL_STORAGE_KEY = 'wiki-ai-detail-level';
const ROLES_WITH_ATTACH = new Set(['system_admin', 'workspace_admin', 'knowledge_curator', 'editor']);

function getStoredDetailLevel(): DetailLevel {
  try {
    const stored = localStorage.getItem(DETAIL_STORAGE_KEY);
    if (stored === 'concise' || stored === 'standard' || stored === 'report') return stored;
  } catch { /* ignore */ }
  return 'standard';
}

export function PromptPanel() {
  const { currentUser } = useAuth();
  const { sendMessage, isStreaming, cancelStream } = useChat();
  const navigate = useNavigate();
  const location = useLocation();
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const [text, setText] = useState('');
  const [detailLevel, setDetailLevel] = useState<DetailLevel>(getStoredDetailLevel);

  const canAttach = currentUser ? ROLES_WITH_ATTACH.has(currentUser.role) : false;
  const tokenEstimate = text.length > 0 ? Math.ceil(text.length / 4) : 0;

  const autoResize = useCallback(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${el.scrollHeight}px`;
  }, []);

  useEffect(() => {
    autoResize();
  }, [text, autoResize]);

  const handleDetailChange = (e: ChangeEvent<HTMLSelectElement>) => {
    const val = e.target.value as DetailLevel;
    setDetailLevel(val);
    localStorage.setItem(DETAIL_STORAGE_KEY, val);
  };

  const handleSubmit = useCallback(() => {
    const trimmed = text.trim();
    if (!trimmed || isStreaming) return;
    sendMessage(trimmed, detailLevel);
    setText('');
    if (location.pathname !== '/chat') {
      navigate('/chat');
    }
  }, [text, isStreaming, sendMessage, detailLevel, location.pathname, navigate]);

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleAttachClick = () => {
    // Stub: file picker placeholder
  };

  return (
    <div className={styles.panel}>
      <div className={styles.row}>
        <select
          className={styles.detailSelect}
          value={detailLevel}
          onChange={handleDetailChange}
          aria-label="Detail level"
        >
          <option value="concise">Concise</option>
          <option value="standard">Standard</option>
          <option value="report">Report</option>
        </select>

        <div className={styles.textareaWrapper}>
          <textarea
            ref={textareaRef}
            className={styles.textarea}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask a question..."
            rows={1}
          />
          {tokenEstimate > 0 && (
            <span className={styles.tokenEstimate}>~{tokenEstimate} tokens</span>
          )}
        </div>

        <div className={styles.actions}>
          {canAttach && (
            <button
              type="button"
              className={`${styles.iconButton} ${styles.attachButton}`}
              onClick={handleAttachClick}
              aria-label="Attach file"
            >
              📎
            </button>
          )}

          {isStreaming ? (
            <>
              <button
                type="button"
                className={`${styles.iconButton} ${styles.cancelButton}`}
                onClick={cancelStream}
                aria-label="Cancel"
              >
                ⬜
              </button>
              <div className={styles.loadingDots}>
                <span />
                <span />
                <span />
              </div>
            </>
          ) : (
            <button
              type="button"
              className={`${styles.iconButton} ${styles.sendButton}`}
              onClick={handleSubmit}
              disabled={!text.trim() || isStreaming}
              aria-label="Send"
            >
              ➤
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
