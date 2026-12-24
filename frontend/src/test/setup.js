import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, expect, vi } from "vitest";
import { resetFakeApi, unexpectedRequests, fakeFetch } from "./fakeApi.js";

beforeEach(() => {
  resetFakeApi();
  vi.stubGlobal("fetch", fakeFetch);
  vi.spyOn(XMLHttpRequest.prototype, "open").mockImplementation((method, url) => {
    unexpectedRequests.push(`${method} ${url}`);
    throw new Error(`Real request blocked: ${method} ${url}`);
  });
  // jsdom does not implement scrolling.
  vi.stubGlobal("scrollTo", vi.fn());
});

afterEach(() => {
  cleanup();
  localStorage.clear();
  sessionStorage.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  // The app ignores some failed requests, so throwing is not enough. Check the
  // list too, so a request with no fake answer always fails the test.
  expect(unexpectedRequests).toEqual([]);
});
