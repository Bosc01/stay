import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { answer, answerWithError, greenTriage, redTriage } from "./fakeApi.js";
import { button, goToQuestion1, renderApp, submitTriage } from "./helpers.jsx";

const heading = (name) => screen.getByRole("heading", { level: 1, name });

/** Waits for the green result. Typing before focus settles would lose letters. */
async function greenResult() {
  await waitFor(() => expect(heading("Barking at the window")).toHaveFocus());
}

test("focus follows the owner from screen to screen", async () => {
  answer("POST /triage", greenTriage);
  const user = renderApp();
  // Nothing should move on the first page load.
  expect(document.body).toHaveFocus();
  expect(document.title).toBe("Stay - Dog Behavior Triage");

  await goToQuestion1(user);
  expect(heading("Question 1 of 3")).toHaveFocus();
  expect(document.title).toBe("Question 1 of 3 - Stay");

  await user.click(button("Back"));
  expect(heading("Something happened with your dog.")).toHaveFocus();
  expect(document.title).toBe("Stay - Dog Behavior Triage");

  await user.click(button("Already know what you want to ask?"));
  expect(heading("What do you want to know?")).toHaveFocus();

  await user.click(button("← Back"));
  await submitTriage(user);
  const result = await screen.findByRole("heading", { name: "Barking at the window" });
  // Focus moves in an effect, which can run just after the text appears.
  await waitFor(() => expect(result).toHaveFocus());
  // The severity badge sits above the heading, so it has to be read with it.
  expect(result).toHaveAccessibleDescription("Low Concern");
  expect(document.title).toBe("Your result - Stay");
});

test("the wait for a triage is announced", async () => {
  let finish;
  answer("POST /triage", new Promise((resolve) => (finish = resolve)));
  const user = renderApp();
  await submitTriage(user);

  expect(screen.getByRole("status")).toHaveTextContent(
    "Reading your answers. This usually takes about 10 seconds."
  );
  expect(button("Reading your answers")).toBeDisabled();

  finish(greenTriage);
  expect(await screen.findByText(greenTriage.first_step)).toBeInTheDocument();
});

test("a red result puts a professional first and hides the home advice", async () => {
  answer("POST /triage", redTriage);
  const user = renderApp();
  await submitTriage(user);

  const gate = await screen.findByRole("alertdialog", {
    name: "Bruno needs professional support before anything else.",
  });
  await waitFor(() =>
    expect(heading(/Bruno needs professional support/)).toHaveFocus()
  );
  expect(gate).toHaveAccessibleDescription(/contact a certified professional/);
  expect(screen.queryByText(redTriage.first_step)).not.toBeInTheDocument();

  await user.tab();
  expect(within(gate).getByRole("link", { name: "Find a certified behaviorist" })).toHaveFocus();

  await user.click(button("See full triage anyway"));
  expect(heading("Fear aggression toward visitors")).toHaveFocus();
  expect(heading("Fear aggression toward visitors")).toHaveAccessibleDescription(
    "High Concern"
  );
});

test("the follow-up question announces its error and its answer", async () => {
  answer("POST /triage", greenTriage);
  answerWithError("POST /followup-question", "The service is busy.");
  const user = renderApp();
  await submitTriage(user);
  await greenResult();

  const box = screen.getByRole("textbox", {
    name: "Have a specific question about Bruno's situation?",
  });
  await user.type(box, "How long will it take?{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("The service is busy.");

  answer("POST /followup-question", { answer: "About **two weeks**." });
  await user.click(button("Send"));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("About two weeks.")
  );
});

test("the email box has a label and focus moves to the confirmation", async () => {
  answer("POST /triage", greenTriage);
  answerWithError("POST /followup", "The service is busy.");
  const user = renderApp();
  await submitTriage(user);
  await greenResult();

  await user.type(
    screen.getByRole("textbox", { name: "Your email address" }),
    "owner@example.com"
  );
  await user.click(button("Email me"));
  expect(await screen.findByRole("alert")).toHaveTextContent("The service is busy.");

  answer("POST /followup", { ok: true });
  await user.click(button("Email me"));
  const saved = await screen.findByText(/sending your results for Bruno now/);
  await waitFor(() => expect(saved).toHaveFocus());
});
