import { TipOfTheDay } from '../types';

export const mockTips: TipOfTheDay[] = [
  {
    id: 'tip_001',
    title: 'Use Trust Levels to Gauge Source Reliability',
    body: 'Every document in the knowledge base has a trust level from 1 to 5. Level 5 documents have been verified by a system administrator and are considered authoritative. When you see citations in a response, check the trust badge to understand how much confidence to place in that source.',
    sourceCitation: 'Knowledge Base Administration v3.0',
    trustBadge: 'verified',
    articleUrl: '#/documents/doc_011',
  },
  {
    id: 'tip_002',
    title: 'Adjust Detail Level for Better Answers',
    body: 'You can set your preferred response detail level to concise, standard, or report. Concise mode gives you quick answers with key citations. Standard mode provides balanced explanations. Report mode generates comprehensive responses with full source attribution, ideal for research tasks.',
    sourceCitation: 'API Reference Manual v2.1',
    trustBadge: 'verified',
    articleUrl: '#/documents/doc_003',
  },
  {
    id: 'tip_003',
    title: 'Check Citations to Verify Information',
    body: 'Every AI-generated response includes citations labeled K (knowledge base), D (uploaded document), or W (web source). Click on any citation to view the original source excerpt. This transparency helps you verify the accuracy of responses and trace information back to its origin.',
    sourceCitation: 'Process Governance Framework v1.0',
    trustBadge: 'reviewed',
  },
  {
    id: 'tip_004',
    title: 'Document Versioning Preserves Citation Integrity',
    body: 'When a knowledge base document is updated, previous versions are archived. Citations from past conversations still link to the exact version that was referenced. This means your historical research remains accurate even as documents evolve over time.',
    sourceCitation: 'Knowledge Base Administration v3.0',
    trustBadge: 'verified',
    articleUrl: '#/documents/doc_011',
  },
  {
    id: 'tip_005',
    title: 'Use Tags to Filter Your Knowledge Base Searches',
    body: 'Documents are tagged with relevant topics like "security," "architecture," or "deployment." When browsing the document library, use tag filters to narrow results to your area of interest. Combining multiple tags creates an intersection filter, showing only documents that match all selected tags.',
    sourceCitation: 'User Interface Design System v1.0',
    trustBadge: 'reviewed',
    articleUrl: '#/documents/doc_009',
  },
];

export function getTipOfTheDay(): TipOfTheDay {
  const dayIndex = Math.floor(Date.now() / (1000 * 60 * 60 * 24));
  return mockTips[dayIndex % mockTips.length];
}
