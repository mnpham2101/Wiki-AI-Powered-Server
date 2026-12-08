interface PlaceholderViewProps {
  name: string;
}

export function PlaceholderView({ name }: PlaceholderViewProps) {
  return (
    <div style={{ padding: 'var(--spacing-xl)', color: 'var(--color-text-primary)' }}>
      <h1>{name}</h1>
      <p>This view is under construction.</p>
    </div>
  );
}
