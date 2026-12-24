import axe from "axe-core";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { expect } from "vitest";
import App from "../App.jsx";

export function renderApp() {
  render(
    <MemoryRouter>
      <App />
    </MemoryRouter>
  );
  return userEvent.setup();
}

export const button = (name) => screen.getByRole("button", { name });

export async function goToQuestion1(user) {
  await user.click(button("Tell us what's going on"));
}

export async function goToQuestion2(user) {
  await goToQuestion1(user);
  await user.type(screen.getByLabelText("What's your dog's name?"), "Bruno");
  await user.click(button("Excessive barking or whining"));
  await user.click(button("Next"));
}

export async function goToQuestion3(user) {
  await goToQuestion2(user);
  await user.click(button("Other dogs"));
  await user.click(button("Over a year"));
  await user.click(button("Next"));
}

export async function submitTriage(user) {
  await goToQuestion3(user);
  await user.type(
    screen.getByRole("textbox", { name: "What have you tried so far?" }),
    "Longer walks"
  );
  await user.click(button("See what's going on"));
}

/** Runs axe on the whole page. jsdom has no layout, so it cannot judge contrast. */
export async function expectNoAxeViolations() {
  const { violations } = await axe.run(document.body, {
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html)}`)).toEqual([]);
}
