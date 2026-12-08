import { useEffect, useRef, useMemo } from 'react';
import { marked } from 'marked';
import hljs from 'highlight.js';
import mermaid from 'mermaid';
import { Citation } from '@/types';
import { CitationBadge } from './CitationBadge';
import styles from './RichRenderer.module.css';

interface RichRendererProps {
  content: string;
  citations?: Citation[];
  onCitationClick?: (citation: Citation) => void;
  onImageClick?: (src: string) => void;
}

mermaid.initialize({ startOnLoad: false, theme: 'default' });

let mermaidCounter = 0;

function renderMermaidBlocks(container: HTMLElement) {
  const mermaidBlocks = container.querySelectorAll<HTMLElement>('code.language-mermaid');
  mermaidBlocks.forEach(async (block) => {
    const wrapper = block.closest('pre');
    if (!wrapper) return;
    const source = block.textContent ?? '';
    const id = `mermaid-${++mermaidCounter}`;
    try {
      const { svg } = await mermaid.render(id, source);
      const div = document.createElement('div');
      div.className = styles.mermaidContainer;
      div.innerHTML = svg;
      wrapper.replaceWith(div);
    } catch {
      // Keep the code block as fallback
    }
  });
}

function addCodeBlockFeatures(container: HTMLElement) {
  container.querySelectorAll<HTMLElement>('pre > code').forEach((codeEl) => {
    if (codeEl.classList.contains('language-mermaid')) return;

    // Detect language
    const langClass = Array.from(codeEl.classList).find((c) => c.startsWith('language-'));
    const lang = langClass?.replace('language-', '') ?? '';

    // Highlight
    if (lang && hljs.getLanguage(lang)) {
      hljs.highlightElement(codeEl);
    } else {
      hljs.highlightElement(codeEl);
    }

    const pre = codeEl.parentElement!;
    pre.classList.add(styles.codeBlock);

    // Language label
    if (lang) {
      const label = document.createElement('span');
      label.className = styles.langLabel;
      label.textContent = lang;
      pre.appendChild(label);
    }

    // Copy button
    const copyBtn = document.createElement('button');
    copyBtn.className = styles.copyBtn;
    copyBtn.textContent = 'Copy';
    copyBtn.type = 'button';
    copyBtn.addEventListener('click', () => {
      navigator.clipboard.writeText(codeEl.textContent ?? '');
      copyBtn.textContent = 'Copied!';
      setTimeout(() => { copyBtn.textContent = 'Copy'; }, 2000);
    });
    pre.appendChild(copyBtn);

    // Line numbers for blocks > 5 lines
    const lines = (codeEl.textContent ?? '').split('\n');
    if (lines.length > 5) {
      pre.classList.add(styles.withLineNumbers);
      codeEl.dataset.lines = String(lines.length);
    }
  });
}

export function RichRenderer({ content, citations, onCitationClick, onImageClick }: RichRendererProps) {
  const contentRef = useRef<HTMLDivElement>(null);

  const citationMap = useMemo(() => {
    const map = new Map<string, Citation>();
    citations?.forEach((c) => map.set(c.label, c));
    return map;
  }, [citations]);

  // Convert markdown to HTML, replacing citation patterns with placeholders
  const htmlContent = useMemo(() => {
    marked.setOptions({
      gfm: true,
      breaks: false,
    });
    return marked.parse(content) as string;
  }, [content]);

  useEffect(() => {
    const el = contentRef.current;
    if (!el) return;
    addCodeBlockFeatures(el);
    renderMermaidBlocks(el);

    // Image click handlers
    el.querySelectorAll<HTMLImageElement>('img').forEach((img) => {
      img.style.maxWidth = '100%';
      img.style.cursor = 'pointer';
      img.addEventListener('click', () => onImageClick?.(img.src));
    });
  }, [htmlContent, onImageClick]);

  // Split HTML by citation patterns and render with CitationBadge components
  const parts = useMemo(() => {
    const regex = /\[([KDW]\d+)\]/g;
    const result: Array<{ type: 'html'; value: string } | { type: 'citation'; label: string }> = [];
    let lastIndex = 0;
    let match: RegExpExecArray | null;

    while ((match = regex.exec(htmlContent)) !== null) {
      if (match.index > lastIndex) {
        result.push({ type: 'html', value: htmlContent.slice(lastIndex, match.index) });
      }
      result.push({ type: 'citation', label: match[1] });
      lastIndex = regex.lastIndex;
    }
    if (lastIndex < htmlContent.length) {
      result.push({ type: 'html', value: htmlContent.slice(lastIndex) });
    }
    return result;
  }, [htmlContent]);

  const hasCitations = parts.some((p) => p.type === 'citation');

  if (!hasCitations) {
    return (
      <div
        ref={contentRef}
        className={styles.richContent}
        dangerouslySetInnerHTML={{ __html: htmlContent }}
      />
    );
  }

  return (
    <div ref={contentRef} className={styles.richContent}>
      {parts.map((part, i) => {
        if (part.type === 'html') {
          return <span key={i} dangerouslySetInnerHTML={{ __html: part.value }} />;
        }
        const citation = citationMap.get(part.label);
        const citType = part.label.startsWith('K')
          ? 'core'
          : part.label.startsWith('D')
            ? 'user_document'
            : 'web';
        return (
          <CitationBadge
            key={i}
            label={part.label}
            type={citation?.type ?? citType}
            onClick={() => citation && onCitationClick?.(citation)}
          />
        );
      })}
    </div>
  );
}
