import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { answer, errorResponse } from "./fakeApi.js";
import {
  button,
  goToQuestion1,
  goToQuestion2,
  goToQuestion3,
  renderApp,
  submitTriage,
} from "./helpers.jsx";

const progress = () => screen.getByRole("progressbar", { name: "Progress" });

test("question 1 labels its fields and shows one selected behavior", async () => {
  const user = renderApp();
  await goToQuestion1(user);

  expect(progress()).toHaveAttribute("aria-valuetext", "Question 1 of 3");
  expect(screen.getByLabelText("What's your dog's name?")).toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Your experience with dogs (optional)" })).toBeInTheDocument();

  const behaviors = within(screen.getByRole("group", { name: "What's going on?" }));
  const barking = behaviors.getByRole("button", { name: /barking or whining/ });
  const other = behaviors.getByRole("button", { name: "Other" });
  expect(barking).toHaveAttribute("aria-pressed", "false");

  await user.click(barking);
  expect(barking).toHaveAttribute("aria-pressed", "true");

  await user.click(other);
  expect(other).toHaveAttribute("aria-pressed", "true");
  expect(barking).toHaveAttribute("aria-pressed", "false");

  const intensity = screen.getByRole("slider", { name: /How intense is it/ });
  expect(intensity).toHaveAttribute("aria-valuetext", "Moderate");
});

test("owner experience can be chosen and cleared with the keyboard", async () => {
  const user = renderApp();
  await goToQuestion1(user);

  await user.tab();
  expect(screen.getByLabelText("What's your dog's name?")).toHaveFocus();
  await user.tab();
  expect(button("First-time owner")).toHaveFocus();
  await user.keyboard(" ");
  expect(button("First-time owner")).toHaveAttribute("aria-pressed", "true");
  await user.keyboard("{Enter}");
  expect(button("First-time owner")).toHaveAttribute("aria-pressed", "false");
});

test("question 1 announces what is missing", async () => {
  const user = renderApp();
  await goToQuestion1(user);

  await user.click(button("Next"));
  expect(screen.getByRole("alert")).toHaveTextContent("Please enter your dog's name.");
  expect(screen.getByLabelText("What's your dog's name?")).toHaveFocus();

  await user.keyboard("Bruno");
  await user.click(button("Next"));
  expect(screen.getByRole("alert")).toHaveTextContent("Please select a behavior type.");
});

test("question 2 takes several triggers but one duration", async () => {
  const user = renderApp();
  await goToQuestion2(user);

  expect(progress()).toHaveAttribute("aria-valuetext", "Question 2 of 3");
  const triggers = screen.getByRole("group", { name: "When does it happen?" });
  expect(triggers).toHaveAccessibleDescription("Select all triggers that apply.");
  const durations = screen.getByRole("group", {
    name: "How long has this been going on?",
  });

  await user.click(button("Next"));
  expect(screen.getByRole("alert")).toHaveTextContent("Select at least one trigger.");

  button("Children").focus();
  await user.keyboard("{Enter}");
  button("Other dogs").focus();
  await user.keyboard(" ");
  expect(within(triggers).getAllByRole("button", { pressed: true })).toHaveLength(2);

  await user.click(button("Next"));
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Please select how long this has been going on."
  );

  await user.click(button("Over a year"));
  await user.click(button("6–12 months"));
  expect(within(durations).getAllByRole("button", { pressed: true })).toEqual([
    button("6–12 months"),
  ]);
});

test("question 3 labels the box and says why an empty one is refused", async () => {
  const user = renderApp();
  await goToQuestion3(user);

  expect(progress()).toHaveAttribute("aria-valuetext", "Question 3 of 3");
  const trainer = screen.getByRole("group", { name: "Has your dog seen a trainer?" });
  const never = within(trainer).getByRole("button", { name: "Never" });
  await user.click(never);
  expect(never).toHaveAttribute("aria-pressed", "true");

  await user.click(button("See what's going on"));
  const box = screen.getByRole("textbox", { name: "What have you tried so far?" });
  expect(box).toHaveFocus();
  expect(box).toBeInvalid();
  expect(box).toHaveAccessibleDescription(/Please tell us what you have tried so far/);

  await user.keyboard("Longer walks");
  expect(box).toBeValid();
});

test("a failed triage is announced and focus goes back to the button", async () => {
  let fail;
  answer("POST /triage", new Promise((resolve) => (fail = resolve)));
  const user = renderApp();
  await submitTriage(user);

  // A browser drops focus from a button that becomes disabled. jsdom does not,
  // and it ignores blur() on one, so go through another control.
  button("Stay, home").focus();
  button("Stay, home").blur();
  expect(document.body).toHaveFocus();
  fail(errorResponse("The service is busy."));

  expect(await screen.findByRole("alert")).toHaveTextContent("The service is busy.");
  // Focus moves in an effect, which can run just after the text appears.
  await waitFor(() => expect(button("See what's going on")).toHaveFocus());
});
