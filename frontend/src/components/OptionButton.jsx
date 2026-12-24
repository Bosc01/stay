export default function OptionButton({ label, selected, onClick }) {
  return (
    <button
      className={`option-btn${selected ? " selected" : ""}`}
      onClick={onClick}
      type="button"
      aria-pressed={selected}
    >
      {label}
    </button>
  );
}
