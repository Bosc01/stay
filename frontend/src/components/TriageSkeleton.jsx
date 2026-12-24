export default function TriageSkeleton() {
  return (
    <div className="triage-skeleton" aria-hidden="true">
      <div className="triage-skeleton__band">
        <span className="triage-skeleton__salutation" />
        <div className="result-badge-row">
          <span className="triage-skeleton__pill" />
        </div>
        <div className="triage-skeleton__heading" />
      </div>
      <div className="triage-skeleton__card" />
      <div className="triage-skeleton__card" />
    </div>
  );
}
