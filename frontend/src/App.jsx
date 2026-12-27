import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import Landing from "./screens/Landing.jsx";
import Question1 from "./screens/Question1.jsx";
import Question2 from "./screens/Question2.jsx";
import Question3 from "./screens/Question3.jsx";
import TriageResult from "./screens/TriageResult.jsx";
import Ask from "./screens/Ask.jsx";
import SiteFooter from "./components/SiteFooter.jsx";
import StayHeaderLogo from "./components/StayHeaderLogo.jsx";
import ErrorBoundary from "./components/ErrorBoundary.jsx";
import { logFunnelEvent } from "./api.js";
import { getProfileSessionIds } from "./profileHistory.js";
import usePageTitle from "./utils/usePageTitle.js";

const SCREENS = ["landing", "q1", "q2", "q3", "result", "ask"];

// Landing keeps the default title.
const PAGE_TITLES = {
  q1: "Question 1 of 3",
  q2: "Question 2 of 3",
  q3: "Question 3 of 3",
  result: "Your result",
  ask: "Ask a question",
};

const INITIAL_INTAKE = {
  behavior_type: "",
  behavior_intensity: 2,
  behavior_description: null,
  dog_name: null,
  owner_experience: null,
  prior_training: null,
  referral_source: null,
  sudden_onset: false,
  triggers: [],
  duration: "",
  already_tried: "",
  email: null,
  session_id: null,
};

const IOS_INSTALL_BANNER_KEY = "stay_ios_install_banner_dismissed";

/** The screen this history entry asks for, unless its answers are gone, as after a reload. */
function screenToShow(wanted, intake, result) {
  if (!SCREENS.includes(wanted)) return "landing";
  if (wanted === "result" && !result) return "landing";
  if ((wanted === "q2" || wanted === "q3") && !intake.behavior_type) return "landing";
  return wanted;
}

export default function App() {
  const navigate = useNavigate();
  const { state: entry, search } = useLocation();
  const [intake, setIntake] = useState(INITIAL_INTAKE);
  const [result, setResult] = useState(null);
  const screen = screenToShow(entry?.screen, intake, result);
  const [showIosInstallBanner, setShowIosInstallBanner] = useState(false);
  const mainRef = useRef(null);
  const shownScreenRef = useRef(screen);

  usePageTitle(PAGE_TITLES[screen]);

  useEffect(() => {
    const ref = new URLSearchParams(window.location.search).get("ref")?.trim();
    if (ref) {
      setIntake((prev) => ({ ...prev, referral_source: ref }));
    }
  }, []);

  useEffect(() => {
    try {
      if (sessionStorage.getItem(IOS_INSTALL_BANNER_KEY) === "1") return;
      const ua = navigator.userAgent || "";
      if (!/iPhone/.test(ua)) return;
      if (window.navigator.standalone !== false) return;
      setShowIosInstallBanner(true);
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    const ping = () => {
      fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/health`)
        .catch(() => {});
    };
    ping();
    const interval = setInterval(ping, 4 * 60 * 1000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    // A returning owner; the server decides whether it counts as a 7-day return.
    logFunnelEvent(getProfileSessionIds()[0], "visit");
  }, []);

  useEffect(() => {
    window.scrollTo(0, 0);
    // Each screen replaces the last one, so the pressed button is gone. Start
    // keyboard and screen reader users at the new heading, but leave the first
    // page load alone.
    if (shownScreenRef.current === screen) return;
    shownScreenRef.current = screen;
    mainRef.current?.querySelector("h1")?.focus({ preventScroll: true });
  }, [screen]);

  // Each screen is a history entry, so the browser's Back button goes one screen
  // back instead of leaving the site.
  const setScreen = (next) => {
    if (next === screen) return;
    if (entry?.from === next) {
      navigate(-1);
      return;
    }
    navigate({ pathname: "/", search }, { state: { screen: next, from: screen } });
  };

  const update = (fields) => setIntake((prev) => ({ ...prev, ...fields }));
  const currentStep = SCREENS.indexOf(screen);

  const resetToStart = () => {
    const ref = new URLSearchParams(window.location.search).get("ref")?.trim() || null;
    setIntake({ ...INITIAL_INTAKE, referral_source: ref });
    setResult(null);
    setScreen("landing");
    try {
      sessionStorage.removeItem("stay_q3_support_banner");
    } catch {
      /* ignore */
    }
  };

  const props = { intake, update, setScreen, result, setResult, currentStep };

  const dismissIosInstallBanner = () => {
    try {
      sessionStorage.setItem(IOS_INSTALL_BANNER_KEY, "1");
    } catch {
      /* ignore */
    }
    setShowIosInstallBanner(false);
  };

  return (
    <div className="app">
      {showIosInstallBanner ? (
        <div className="ios-install-banner" role="region" aria-label="Install app">
          <p className="ios-install-banner__text">
            <span aria-hidden="true">⬆ </span>
            Tap the share button below, then "Add to Home Screen"
          </p>
          <button
            type="button"
            className="ios-install-banner__dismiss"
            aria-label="Dismiss"
            onClick={dismissIosInstallBanner}
          >
            ×
          </button>
        </div>
      ) : null}
      <div className="app-frame">
        <header className="app-header">
          <button
            type="button"
            className="logo logo-mark-btn"
            onClick={() => setScreen("landing")}
            aria-label="Stay, home"
          >
            <StayHeaderLogo />
          </button>
        </header>
        <main
          ref={mainRef}
          className={`app-main${
            screen === "result" ? " app-main--letter" : ""
          }`}
        >
          {screen === "landing" && (
            <ErrorBoundary>
              <Landing {...props} />
            </ErrorBoundary>
          )}
          {screen === "q1" && (
            <ErrorBoundary>
              <Question1 {...props} />
            </ErrorBoundary>
          )}
          {screen === "q2" && (
            <ErrorBoundary>
              <Question2 {...props} />
            </ErrorBoundary>
          )}
          {screen === "q3" && (
            <ErrorBoundary>
              <Question3 {...props} />
            </ErrorBoundary>
          )}
          {screen === "result" && (
            <ErrorBoundary>
              <TriageResult
                {...props}
                sessionId={result?.session_id ?? null}
                resetToStart={resetToStart}
              />
            </ErrorBoundary>
          )}
          {screen === "ask" && (
            <ErrorBoundary>
              <Ask {...props} />
            </ErrorBoundary>
          )}
        </main>
        <SiteFooter />
      </div>
    </div>
  );
}

