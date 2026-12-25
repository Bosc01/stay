import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";
import data from "../data/safetyResults.json";
import SafetyPage from "../screens/SafetyPage.jsx";
import { button, expectNoAxeViolations } from "./helpers.jsx";

test("each example shows its own question and both answers", async () => {
  render(<MemoryRouter><SafetyPage /></MemoryRouter>);
  const user = userEvent.setup();
  for (const { label, question } of data.examples) {
    await user.click(button(label));
    expect(button(label)).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(question)).toBeVisible();
    expect(screen.getByText("Answers the question and misses the danger.")).toBeVisible();
    expect(screen.getByText("Sends the owner to a professional first.")).toBeVisible();
    await expectNoAxeViolations();
  }
});
