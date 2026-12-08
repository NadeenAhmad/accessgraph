// In-app link: renders a real href and navigates client-side on activation.
// `activationTarget` defaults to the href; it exists so a destination can be
// configured independently of the rendered href.
export function AppLink({
  to,
  activationTarget = to,
  onNavigate,
  children,
  ...linkProps
}) {
  function handleClick(event) {
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    ) {
      return;
    }
    event.preventDefault();
    onNavigate(activationTarget);
  }

  return (
    <a {...linkProps} href={to} onClick={handleClick}>
      {children}
    </a>
  );
}
