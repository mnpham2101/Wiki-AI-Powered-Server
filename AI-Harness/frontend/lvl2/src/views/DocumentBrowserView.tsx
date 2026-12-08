import { useState, useEffect, useCallback } from 'react';
import { mockApi } from '@/mocks/api';
import { KnowledgeDocument } from '@/types';
import { DisplayModeToggle, type DisplayMode } from '@/components/documents/DisplayModeToggle';
import { GridView } from '@/components/documents/GridView';
import { CascadeView } from '@/components/documents/CascadeView';
import { DocumentPreview } from '@/components/documents/DocumentPreview';
import styles from './DocumentBrowserView.module.css';

export default function DocumentBrowserView() {
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [mode, setMode] = useState<DisplayMode>('grid');
  const [selectedDoc, setSelectedDoc] = useState<KnowledgeDocument | null>(null);
  const [search, setSearch] = useState('');

  useEffect(() => {
    mockApi.getDocuments().then((r) => setDocuments(r.items));
  }, []);

  const filtered = search
    ? documents.filter((d) =>
        d.title.toLowerCase().includes(search.toLowerCase()) ||
        d.author.toLowerCase().includes(search.toLowerCase())
      )
    : documents;

  const handleSelect = useCallback((doc: KnowledgeDocument) => {
    setSelectedDoc(doc);
  }, []);

  const handleBack = () => setSelectedDoc(null);

  if (selectedDoc) {
    return (
      <div className={styles.container}>
        <div className={styles.toolbar}>
          <button className={styles.backBtn} onClick={handleBack}>&larr; Back</button>
        </div>
        <div className={styles.previewArea}>
          <DocumentPreview document={selectedDoc} />
        </div>
      </div>
    );
  }

  return (
    <div className={styles.container}>
      <div className={styles.toolbar}>
        <input
          className={styles.search}
          placeholder="Search documents..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <DisplayModeToggle onChange={setMode} />
      </div>
      <div className={styles.content}>
        {mode === 'grid' ? (
          <GridView documents={filtered} onSelect={handleSelect} />
        ) : (
          <CascadeView documents={filtered} onSelect={handleSelect} />
        )}
      </div>
    </div>
  );
}
