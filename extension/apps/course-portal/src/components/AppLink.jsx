export function AppLink({ to, activationTarget = to, onNavigate, children, ...linkProps }) {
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
