import { useEffect, useRef, useState } from "react";
import ProgressBar from "../components/ProgressBar.jsx";
import TriageSkeleton from "../components/TriageSkeleton.jsx";
import WaitText from "../components/WaitText.jsx";
import { submitTriage } from "../api.js";
import { sanitizeApiErrorMessage } from "../utils/sanitizeApiErrorMessage.js";
import useReturnFocus from "../utils/useReturnFocus.js";

const ALREADY_TRIED_SUPPORT_KEYWORDS = [
  "surrender",
  "give up",
  "rehome",
  "can't do this",
  "giving up",
  "last resort",
  "run out of options",
  "don't know what to do",
];

function alreadyTriedHasSupportKeyword(text) {
  const lower = String(text || "").toLowerCase();
  return ALREADY_TRIED_SUPPORT_KEYWORDS.some((kw) => lower.includes(kw.toLowerCase()));
}

/** Once set in-session, support banner stays eligible for this tab until cleared (e.g. Start Over). */
const Q3_SUPPORT_BANNER_SESSION_KEY = "stay_q3_support_banner";

const PRIOR_TRAINING_OPTIONS = [
  "Never",
  "Yes, didn't help",
  "Yes, it helped",
];

export default function Question3({
  intake,
  update,
  setScreen,
  setResult,
  currentStep,
}) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [triedShakeKey, setTriedShakeKey] = useState(0);
  const [showSupportBanner, setShowSupportBanner] = useState(false);
  const supportBannerLockedRef = useRef(false);
  const triedInputRef = useRef(null);
  const submitRef = useRef(null);

  const triedMissing =
    triedShakeKey > 0 && !String(intake.already_tried || "").trim();

  useReturnFocus(loading, submitRef);

  useEffect(() => {
    // The new key replaces the textarea to replay the shake, so focus it here,
    // after the swap.
    if (triedShakeKey > 0) triedInputRef.current?.focus();
  }, [triedShakeKey]);

  useEffect(() => {
    try {
      if (sessionStorage.getItem(Q3_SUPPORT_BANNER_SESSION_KEY) === "1") {
        supportBannerLockedRef.current = true;
        setShowSupportBanner(true);
      }
    } catch {
      /* private mode */
    }
  }, []);

  useEffect(() => {
    if (supportBannerLockedRef.current) return;
    if (!alreadyTriedHasSupportKeyword(intake.already_tried)) return;
    supportBannerLockedRef.current = true;
    setShowSupportBanner(true);
    try {
      sessionStorage.setItem(Q3_SUPPORT_BANNER_SESSION_KEY, "1");
    } catch {
      /* private mode */
    }
  }, [intake.already_tried]);

  const handleSubmit = async () => {
    if (loading) return;
    setLoading(true);
    setError(null);
    try {
      const payload = { ...intake };
      if (!payload.owner_experience) delete payload.owner_experience;
      if (!payload.prior_training) delete payload.prior_training;

      const res = await submitTriage(payload);

      const finalSessionId = res.session_id || crypto.randomUUID();
      setResult({ ...res, session_id: finalSessionId });
      // This intake's id is used up. The logo goes back to landing without a
      // reset, so a second triage must mint its own id, not reuse this one.
      update({ session_id: null });
      setScreen("result");
    } catch (err) {
      setError(
        sanitizeApiErrorMessage(err?.message) ||
          "Something went wrong. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  const handlePrimaryClick = () => {
    if (loading) return;
    if (!String(intake.already_tried || "").trim()) {
      setTriedShakeKey((k) => k + 1);
      return;
    }
    void handleSubmit();
  };

  return (
    <div className="screen">
      <h1 className="visually-hidden" tabIndex={-1}>
        Question 3 of 3
      </h1>
      <ProgressBar step={currentStep} total={4} />

      {/* Always on the page, so a screen reader notices when the text changes. */}
      <p className="visually-hidden" role="status">
        {loading ? (
          <>
            Reading your answers. <WaitText />
          </>
        ) : null}
      </p>

      {loading ? (
        <div className="result-screen triage-loading">
          <TriageSkeleton />
          <p className="triage-loading__caption" aria-hidden="true">
            <WaitText />
          </p>
        </div>
      ) : (
        <>
          <h2 id="tried-heading" className="section-heading">What have you tried so far?</h2>
          <p id="tried-hint" className="subtitle">
            Tell us about any training, vet visits, or changes you&apos;ve already
            made.
          </p>

          <div className="q-field q-field--tight">
            <p id="trainer-label" className="field-label">Has your dog seen a trainer?</p>
            <div className="q-pill-row" role="group" aria-labelledby="trainer-label">
              {PRIOR_TRAINING_OPTIONS.map((opt) => {
                const selected = intake.prior_training === opt;
                return (
                  <button
                    key={opt}
                    type="button"
                    className={`option-btn option-btn--pill${
                      selected ? " selected" : ""
                    }`}
                    onClick={() =>
                      update({
                        prior_training: selected ? null : opt,
                      })
                    }
                    disabled={loading}
                    aria-pressed={selected}
                  >
                    {opt}
                  </button>
                );
              })}
            </div>
          </div>

          {showSupportBanner ? (
            <div role="note" className="q-support-note">
              You&apos;re not out of options. Most behavioral issues are more workable than they
              feel in the moment. Let&apos;s figure out what&apos;s actually going on.
            </div>
          ) : null}

          <div
            key={triedShakeKey}
            className={triedShakeKey > 0 ? "field-shake-once" : undefined}
          >
            <textarea
              id="already-tried-input"
              ref={triedInputRef}
              className="text-input text-input--tall"
              placeholder="e.g. We tried a trainer for 3 sessions, vet said no medical issues..."
              value={intake.already_tried}
              onChange={(e) => update({ already_tried: e.target.value })}
              disabled={loading}
              required
              aria-labelledby="tried-heading"
              aria-describedby={triedMissing ? "tried-error tried-hint" : "tried-hint"}
              aria-invalid={triedMissing ? "true" : undefined}
            />
            {/* The shake is the visible version of this message. */}
            {triedMissing ? (
              <p id="tried-error" className="visually-hidden">
                Please tell us what you have tried so far.
              </p>
            ) : null}
          </div>
        </>
      )}

      {error && <p className="error-text" role="alert">{error}</p>}

      <div className="nav-row nav-row--question">
        <button
          className="btn btn-secondary"
          type="button"
          disabled={loading}
          onClick={() => setScreen("q2")}
        >
          Back
        </button>
        <button
          ref={submitRef}
          type="button"
          className={`btn btn-primary question-primary-btn${
            loading ? " btn-analyzing" : ""
          }`}
          disabled={loading}
          onClick={handlePrimaryClick}
        >
          {loading ? "Reading your answers" : "See what's going on"}
        </button>
      </div>
    </div>
  );
}
