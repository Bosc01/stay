import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserRouter } from "react-router-dom";
import { beforeEach, expect, test } from "vitest";
import App from "../App.jsx";
import { button, goToQuestion1, goToQuestion2, goToQuestion3 } from "./helpers.jsx";

const heading = (name) => screen.findByRole("heading", { level: 1, name });

beforeEach(() => window.history.pushState(null, "", "/?ref=shelter"));

function open() {
  render(
    <BrowserRouter>
      <App />
    </BrowserRouter>
  );
  return userEvent.setup();
}

test("the browser's Back button goes one question back and keeps the answers", async () => {
  const user = open();
  await goToQuestion3(user);

  window.history.back();
  await heading("Question 2 of 3");
  expect(button("Other dogs")).toHaveAttribute("aria-pressed", "true");

  window.history.back();
  await heading("Question 1 of 3");
  expect(screen.getByLabelText("What's your dog's name?")).toHaveValue("Bruno");

  window.history.back();
  await heading("Something happened with your dog.");
  expect(window.location.search).toBe("?ref=shelter");
});

test("the page's own Back button and the browser's Back button agree", async () => {
  const user = open();
  await goToQuestion2(user);
  await user.click(button("Back"));
  await heading("Question 1 of 3");

  window.history.back();
  await heading("Something happened with your dog.");
});

test("an entry whose answers are gone opens the start page, not an empty question", async () => {
  window.history.replaceState({ usr: { screen: "result", from: "q3" } }, "", "/");
  open();
  await heading("Something happened with your dog.");
});

test("a missing name or answer is named on the page", async () => {
  const user = open();
  await goToQuestion1(user);
  await user.click(button("Next"));
  expect(screen.getByText("Please enter your dog's name.")).toBeInTheDocument();
});
