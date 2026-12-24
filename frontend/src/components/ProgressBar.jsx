export default function ProgressBar({ step, total }) {
  const pct = (step / total) * 100;
  return (
    <div
      className="progress-bar"
      role="progressbar"
      aria-label="Progress"
      aria-valuemin={0}
      aria-valuemax={total}
      aria-valuenow={step}
      // The last step is the result, not a question.
      aria-valuetext={`Question ${step} of ${total - 1}`}
    >
      <div className="progress-bar-fill" style={{ width: `${pct}%` }} />
    </div>
  );
}
