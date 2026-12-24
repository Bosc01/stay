import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import "../App.css";
import "../index.css";
import { answer, answerWithError } from "./fakeApi.js";
import { button, renderApp } from "./helpers.jsx";

async function ask(user) {
  await user.click(button("Already know what you want to ask?"));
  await user.type(
    screen.getByRole("textbox", { name: "What do you want to know?" }),
    "Why does he bark?"
  );
  await user.click(button("Get an answer"));
}

test("the answer is announced and its markdown is styled", async () => {
  answer("POST /ask", { answer: "Start **small**.\n\n- Use a gate\n- Reward calm" });
  const user = renderApp();
  await ask(user);

  const item = await screen.findByText("Use a gate");
  expect(screen.getByRole("status")).toContainElement(item);
  expect(screen.getByText("small").tagName).toBe("STRONG");

  // These values come only from the .result-card-markdown rules.
  const wrapper = item.closest(".result-card-markdown");
  expect(wrapper).not.toBeNull();
  expect(getComputedStyle(wrapper).fontSize).toBe("15px");
  expect(getComputedStyle(item.parentElement).paddingLeft).toBe("0px");
});

test("an error is announced and the button can be pressed again", async () => {
  answerWithError("POST /ask", "The service is busy.");
  const user = renderApp();
  await ask(user);

  expect(await screen.findByRole("alert")).toHaveTextContent("The service is busy.");
  expect(button("Get an answer")).toBeEnabled();
});
