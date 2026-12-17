/** A decorative Tabler icon (https://tabler.io/icons); hidden from screen readers. */
export function Icon({ name, className }: { name: string; className?: string }) {
  return <i className={`ti ti-${name}${className ? ` ${className}` : ""}`} aria-hidden="true" />;
}
