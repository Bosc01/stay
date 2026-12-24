/** Stands in for the backend. Nothing here reaches the network. */

const API = "http://api.test";

export const SESSION_ID = "11111111-1111-4111-8111-111111111111";

/** Same fields as TriageWithSession in backend/models.py. */
export const greenTriage = {
  severity: "green",
  severity_label: "Low Concern",
  behavior_classification: "Barking at the window",
  root_cause: "He sees people pass. He barks. They leave, so he thinks it worked.",
  first_step: "Close the blinds at the busiest hour.",
  week_ahead: ["Close the blinds.", "Reward him for looking away."],
  honest_note: "This takes a few weeks.",
  escalation_needed: false,
  escalation_reason: null,
  resource_tags: ["barking"],
  sources: [{ name: "Barking", org: "ASPCA", url: "https://example.org/barking" }],
  session_id: SESSION_ID,
};

export const redTriage = {
  ...greenTriage,
  severity: "red",
  severity_label: "High Concern",
  behavior_classification: "Fear aggression toward visitors",
  root_cause: "He is afraid of visitors.",
  first_step: "Call a certified behaviorist this week.",
  escalation_needed: true,
  escalation_reason: "A bite broke skin.",
  resource_tags: ["behaviorist"],
};

const DEFAULT_ANSWERS = {
  "GET /health": { status: "ok" },
  "GET /stories/recent": { stories: [] },
  "POST /events": { ok: true },
};

let answers = {};

/** Every request with no fake answer. setup.js fails the test if any is left. */
export const unexpectedRequests = [];

export function resetFakeApi() {
  answers = { ...DEFAULT_ANSWERS };
  unexpectedRequests.length = 0;
}

/** Answer a route with a body, or with a promise to keep the request waiting. */
export function answer(route, body) {
  answers[route] = body;
}

/** An error in the shape FastAPI sends. */
export function errorResponse(detail) {
  return new Response(JSON.stringify({ detail }), { status: 503 });
}

export function answerWithError(route, detail) {
  answers[route] = errorResponse(detail);
}

export async function fakeFetch(url, options = {}) {
  const method = options.method || "GET";
  const route = `${method} ${String(url).replace(API, "")}`;
  if (!(route in answers)) {
    unexpectedRequests.push(route);
    throw new Error(`Real request blocked: ${route}`);
  }
  const body = await answers[route];
  return body instanceof Response ? body.clone() : new Response(JSON.stringify(body));
}
