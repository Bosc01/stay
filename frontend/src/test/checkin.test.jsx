import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { expect, test } from "vitest";
import CheckinReply from "../screens/CheckinReply.jsx";
import WeekOneCheckin from "../screens/WeekOneCheckin.jsx";
import { answer, answerWithError, SESSION_ID } from "./fakeApi.js";
import { button, expectNoAxeViolations } from "./helpers.jsx";

function open(path) {
  answer(`GET /followup/${SESSION_ID}`, { dog_name: "Bruno" });
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/checkin" element={<WeekOneCheckin />} />
        <Route path="/checkin/:sessionId" element={<CheckinReply />} />
      </Routes>
    </MemoryRouter>
  );
}

test("the weekly check-in moves focus with each step and announces an error", async () => {
  answerWithError("POST /checkin/weekly", "The service is busy.");
  const user = userEvent.setup();
  open(`/checkin?session=${SESSION_ID}&week=1`);

  await screen.findByRole("heading", { level: 1, name: "How is Bruno doing?" });
  expect(document.body).toHaveFocus();
  await expectNoAxeViolations();

  await user.click(button("Much worse"));
  expect(
    screen.getByRole("heading", { name: "Did you try the first step we suggested?" })
  ).toHaveFocus();

  await user.click(button("Partially"));
  await user.click(button("Continue"));
  expect(await screen.findByRole("alert")).toHaveTextContent("The service is busy.");
  await expectNoAxeViolations();
});

test("the one tap reply from an email confirms the answer", async () => {
  answer("POST /checkin", { ok: true });
  open(`/checkin/${SESSION_ID}?home=yes&score=4`);

  const thanks = await screen.findByRole("heading", { level: 1, name: /Thank you/ });
  await waitFor(() => expect(thanks).toHaveFocus());
  await expectNoAxeViolations();
});
