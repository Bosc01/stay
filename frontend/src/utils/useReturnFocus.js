import { useEffect, useRef } from "react";

/**
 * A button that is disabled while it saves loses keyboard focus. When the
 * request ends this puts focus back on it, unless the owner has moved on.
 */
export default function useReturnFocus(busy, buttonRef) {
  const wasBusy = useRef(false);

  useEffect(() => {
    if (wasBusy.current && !busy && document.activeElement === document.body) {
      buttonRef.current?.focus({ preventScroll: true });
    }
    wasBusy.current = busy;
  }, [busy, buttonRef]);
}
