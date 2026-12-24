import { useEffect } from "react";

// Matches <title> in index.html.
const DEFAULT_TITLE = "Stay - Dog Behavior Triage";

/** Names the browser tab after the current screen, and puts the default back on leave. */
export default function usePageTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} - Stay` : DEFAULT_TITLE;
    return () => {
      document.title = DEFAULT_TITLE;
    };
  }, [title]);
}
