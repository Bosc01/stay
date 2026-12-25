import { useEffect, useState } from "react";

const SLOW_AFTER_MS = 15_000;
const USUAL = "This usually takes about 10 seconds.";
const SLOW =
  "Still working. If the server was asleep, the first answer can take up to a minute.";

/** What to tell the owner during a wait. The free server sleeps when nobody visits. */
export default function useWaitText(waiting) {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (!waiting) return undefined;
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => {
      clearTimeout(timer);
      setSlow(false);
    };
  }, [waiting]);

  return slow ? SLOW : USUAL;
}
