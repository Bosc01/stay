import { useEffect, useState } from "react";

const SLOW_AFTER_MS = 15_000;

/** What to tell the owner during a wait. The free server sleeps when nobody visits. */
export default function WaitText() {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(timer);
  }, []);

  return slow
    ? "Still working. If the server was asleep, the first answer can take up to a minute."
    : "This usually takes about 10 seconds.";
}
