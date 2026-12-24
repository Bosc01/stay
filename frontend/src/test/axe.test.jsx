import { screen } from "@testing-library/react";
import { test } from "vitest";
import { answer, greenTriage, redTriage } from "./fakeApi.js";
import {
  button,
  expectNoAxeViolations,
  goToQuestion1,
  goToQuestion2,
  goToQuestion3,
  renderApp,
  submitTriage,
} from "./helpers.jsx";

test("landing", async () => {
  answer("GET /stories/recent", {
    stories: [{ dog_name: "Milo", behavior_type: "Barking", update_text: "Better." }],
  });
  renderApp();
  await screen.findByRole("heading", { name: "From owners this week" });
  await expectNoAxeViolations();
});

test.each([
  ["question 1", goToQuestion1],
  ["question 2", goToQuestion2],
  ["question 3", goToQuestion3],
])("%s", async (_name, goToScreen) => {
  const user = renderApp();
  await goToScreen(user);
  await expectNoAxeViolations();
});

test("loading", async () => {
  answer("POST /triage", new Promise(() => {}));
  const user = renderApp();
  await submitTriage(user);
  await expectNoAxeViolations();
});

test("green result", async () => {
  answer("POST /triage", greenTriage);
  const user = renderApp();
  await submitTriage(user);
  await screen.findByText(greenTriage.first_step);
  await expectNoAxeViolations();
});

test("red result, before and after the warning", async () => {
  answer("POST /triage", redTriage);
  const user = renderApp();
  await submitTriage(user);
  await screen.findByRole("alertdialog");
  await expectNoAxeViolations();

  await user.click(button("See full triage anyway"));
  await expectNoAxeViolations();
});

test("ask, with an answer", async () => {
  answer("POST /ask", { answer: "Start small." });
  const user = renderApp();
  await user.click(button("Already know what you want to ask?"));
  await user.type(screen.getByRole("textbox"), "Why?");
  await user.click(button("Get an answer"));
  await screen.findByText("Start small.");
  await expectNoAxeViolations();
});
