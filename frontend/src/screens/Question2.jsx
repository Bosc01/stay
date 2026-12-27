import { useState } from "react";
import ProgressBar from "../components/ProgressBar.jsx";
import OptionButton from "../components/OptionButton.jsx";
import { scrollToId } from "../utils/scrollToId.js";

const TRIGGERS = [
  "Strangers or visitors",
  "Other dogs",
  "Children",
  "Loud noises (thunder, fireworks)",
  "Being left alone",
  "Handling or grooming",
  "Food or treats nearby",
  "No clear trigger",
];

const DURATIONS = [
  "Less than 2 weeks",
  "2–8 weeks",
  "2–6 months",
  "6–12 months",
  "Over a year",
];

export default function Question2({ intake, update, setScreen, currentStep }) {
  const [triggersError, setTriggersError] = useState("");
  const [durationError, setDurationError] = useState("");

  const triggersList = intake.triggers ?? [];
  const selectedCount = triggersList.length;

  const handleNext = () => {
    if (selectedCount === 0) {
      setTriggersError("Select at least one trigger.");
      scrollToId("triggers-error");
      return;
    }
    setTriggersError("");
    if (!intake.duration) {
      setDurationError("Please select how long this has been going on.");
      scrollToId("duration-error");
      return;
    }
    setDurationError("");
    setScreen("q3");
  };

  const toggleTrigger = (trigger) => {
    const current = triggersList;
    const next = current.includes(trigger)
      ? current.filter((t) => t !== trigger)
      : [...current, trigger];
    if (triggersError && next.length > 0) setTriggersError("");
    update({ triggers: next });
  };

  return (
    <div className="screen">
      <h1 className="visually-hidden" tabIndex={-1}>
        Question 2 of 3
      </h1>
      <ProgressBar step={currentStep} total={4} />

      <div className="q-section q-section--first">
        <h2 id="triggers-heading" className="section-heading">When does it happen?</h2>
        <p id="triggers-hint" className="subtitle">Select all triggers that apply.</p>

        <div>
          <div
            className="option-grid question-flow-option-grid"
            role="group"
            aria-labelledby="triggers-heading"
            aria-describedby="triggers-hint"
          >
            {TRIGGERS.map((t) => (
              <OptionButton
                key={t}
                label={t}
                selected={triggersList.includes(t)}
                onClick={() => toggleTrigger(t)}
              />
            ))}
          </div>
          {selectedCount > 0 ? (
            <p className="q-selected-count">
              {selectedCount} selected
            </p>
          ) : null}
          {triggersError ? (
            <p
              id="triggers-error"
              className="error-text"
              role="alert"
            >
              {triggersError}
            </p>
          ) : null}
        </div>
      </div>

      <div className="q-section">
        <h2 id="duration-heading" className="section-heading">
          How long has this been going on?
        </h2>
        <p id="duration-hint" className="subtitle">Select the closest estimate.</p>

        <div>
          <div
            className="option-grid"
            role="group"
            aria-labelledby="duration-heading"
            aria-describedby="duration-hint"
          >
            {DURATIONS.map((d) => (
              <OptionButton
                key={d}
                label={d}
                selected={intake.duration === d}
                onClick={() => {
                  if (durationError) setDurationError("");
                  update({ duration: d });
                }}
              />
            ))}
          </div>
          {durationError ? (
            <p id="duration-error" className="error-text" role="alert">{durationError}</p>
          ) : null}
        </div>
      </div>

      <div className="nav-row nav-row--question">
        <button type="button" className="btn btn-secondary" onClick={() => setScreen("q1")}>
          Back
        </button>
        <button
          type="button"
          className="btn btn-primary question-primary-btn"
          onClick={handleNext}
        >
          Next
        </button>
      </div>
    </div>
  );
}
