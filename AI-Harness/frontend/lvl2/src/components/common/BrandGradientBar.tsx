export function BrandGradientBar() {
  return (
    <div
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        width: '100%',
        height: '4px',
        background: 'var(--brand-gradient)',
        zIndex: 9999,
      }}
      aria-hidden="true"
    />
  );
}
