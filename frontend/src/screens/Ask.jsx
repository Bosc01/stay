import { useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { submitAsk } from "../api.js";
import { sanitizeApiErrorMessage } from "../utils/sanitizeApiErrorMessage.js";
import useReturnFocus from "../utils/useReturnFocus.js";
import useWaitText from "../utils/useWaitText.js";

const BACK_LINK_STYLE = {
  background: "none",
  border: "none",
  // The padding makes the link easier to tap; the margins cancel it out.
  padding: "12px 0",
  color: "var(--paper-300)",
  fontSize: 14,
  cursor: "pointer",
  fontFamily: "inherit",
  textDecoration: "underline",
  margin: "-12px 0 6px",
  display: "inline-block",
};

export default function Ask({ setScreen }) {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [answer, setAnswer] = useState("");
  const submitRef = useRef(null);

  useReturnFocus(loading, submitRef);
  const waitText = useWaitText(loading);

  const handleSubmit = async () => {
    const q = question.trim();
    if (!q || loading) return;
    setLoading(true);
    setError(null);
    setAnswer("");
    try {
      const data = await submitAsk({ question: q });
      setAnswer(String(data?.answer || "").trim());
    } catch (err) {
      setError(
        sanitizeApiErrorMessage(err?.message) ||
          "Something went wrong. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="screen">
      <button
        type="button"
        onClick={() => setScreen("landing")}
        style={BACK_LINK_STYLE}
      >
        ← Back
      </button>

      <h1
        id="ask-heading"
        tabIndex={-1}
        style={{ animation: "fadeInUp 0.25s ease forwards" }}
      >
        What do you want to know?
      </h1>
      <p id="ask-hint" className="subtitle">
        Ask anything about your dog&apos;s behavior. We&apos;ll give you a
        direct answer.
      </p>

      <textarea
        className="text-input"
        placeholder="e.g. My dog lunges at other dogs on leash. Is this fixable at home or do I need a trainer?"
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        style={{ minHeight: 160 }}
        disabled={loading}
        aria-labelledby="ask-heading"
        aria-describedby="ask-hint"
      />

      <div className="nav-row nav-row--question" style={{ marginTop: 16 }}>
        <button
          ref={submitRef}
          type="button"
          className="btn btn-primary question-primary-btn"
          disabled={loading || !question.trim()}
          onClick={handleSubmit}
        >
          {loading ? "Thinking..." : "Get an answer"}
        </button>
      </div>

      {/* Always on the page, so a screen reader notices the wait and the answer. */}
      <div role="status">
        {loading ? (
          <p
            style={{
              margin: "16px 0 0",
              fontSize: 13,
              color: "var(--paper-300)",
              textAlign: "center",
              fontStyle: "italic",
            }}
          >
            {waitText}
          </p>
        ) : null}

        {answer ? (
          <section
            className="result-card"
            aria-label="Answer"
            style={{ marginTop: 24 }}
          >
            <h2 className="result-card-label">Answer</h2>
            <div className="result-card-markdown">
              <ReactMarkdown
                components={{
                  p: ({ node, ...props }) => (
                    <p
                      {...props}
                      className="result-card-body"
                      style={{ marginBottom: "0.9rem" }}
                    />
                  ),
                  strong: ({ node, ...props }) => (
                    <strong {...props} style={{ fontWeight: 600 }} />
                  ),
                  ul: ({ node, ...props }) => (
                    <ul
                      {...props}
                      style={{
                        margin: "0.5rem 0 0.5rem 1.25rem",
                        listStyleType: "disc",
                      }}
                    />
                  ),
                  li: ({ node, ...props }) => (
                    <li {...props} style={{ marginBottom: "0.25rem" }} />
                  ),
                }}
              >
                {answer}
              </ReactMarkdown>
            </div>
          </section>
        ) : null}
      </div>

      {error ? (
        <p className="error-text" role="alert" style={{ marginTop: 16 }}>
          {error}
        </p>
      ) : null}
    </div>
  );
}
