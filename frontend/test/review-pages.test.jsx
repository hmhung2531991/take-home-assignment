// @vitest-environment jsdom

import { act } from "react";
import ReactDOM from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import App from "../src/App";

const reviewPath = "/review-student/proposal-id";
const status = {
  response_value: "accept",
  is_matched: false,
  student_name: "Jamie",
  feedback_recorded: false,
  minimum_availability_date: "2030-01-15",
};

let roots;

beforeEach(() => {
  roots = new Set();
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
});

afterEach(async () => {
  await act(async () => {
    for (const root of roots) root.unmount();
  });
  document.body.replaceChildren();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function mockRequests(...replies) {
  const fetch = vi.fn(async () => {
    if (replies.length === 0) throw new Error("Unexpected follow-up request");
    const [status, data] = await replies.shift();
    return { status, ok: status < 400, json: async () => data };
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

function reviewStatus(decision, extra = {}) {
  return [200, { ...status, response_value: decision, ...extra }];
}

async function showPage(path) {
  const container = document.createElement("div");
  document.body.append(container);
  const root = ReactDOM.createRoot(container);
  roots.add(root);
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <App />
      </MemoryRouter>,
    );
  });
  return { container, root };
}

function deferredResponse() {
  let resolve;
  const promise = new Promise((finish) => { resolve = finish; });
  return { promise, resolve };
}

async function click(element) {
  await act(async () => { element.click(); });
}

async function changeValue(element, value, eventType) {
  const { set } = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(element), "value");
  await act(async () => {
    set.call(element, value);
    element.dispatchEvent(new Event(eventType, { bubbles: true }));
  });
}

describe("app and demo pages", () => {
  test("the browser entrypoint mounts the app", async () => {
    mockRequests([200, []], [200, []]);
    document.body.innerHTML = '<div id="root"></div>';
    const createRoot = vi.spyOn(ReactDOM, "createRoot");
    await act(async () => { await import("../src/main.jsx"); });
    roots.add(createRoot.mock.results[0].value);

    expect(document.querySelector("h1").textContent).toBe("Dev inbox");
    expect(document.body.textContent).toContain("No messages yet.");
  });

  test("the inbox renders email text and local review links", async () => {
    mockRequests([200, [{
      id: 1,
      subject: "Student proposal: Jamie",
      recipient: "alex@example.com",
      body: `Review: http://localhost:5173${reviewPath}/accept or visit http://localhost:5173`,
    }]]);
    const { container } = await showPage("/");
    expect(container.querySelector("article").textContent).toContain("alex@example.com");
    expect(Array.from(container.querySelectorAll("article a"), (link) => link.getAttribute("href")))
      .toEqual([`${reviewPath}/accept`, "/"]);
  });

  test("the inbox reports a failed load", async () => {
    mockRequests([500, {}]);
    const { container } = await showPage("/");
    expect(container.querySelector(".alert-danger").textContent).toContain("Could not load outbox");
  });

  test("the proposal list renders saved responses and can refresh", async () => {
    const proposal = { uuid: "proposal-id", mentor_name: "Alex", student_name: "Jamie", response: {} };
    mockRequests([200, [proposal]], [200, [{ ...proposal, response: { value: "accept" } }]]);
    const { container } = await showPage("/proposals");
    expect(container.querySelector("tbody").textContent).toContain("Jamie");
    await click(container.querySelector("button"));
    expect(JSON.parse(container.querySelector("pre").textContent)).toEqual({ value: "accept" });
  });

  test("the proposal list clears a load error after a successful refresh", async () => {
    const proposal = { uuid: "proposal-id", mentor_name: "Alex", student_name: "Jamie", response: {} };
    mockRequests([500, {}], [200, [proposal]]);
    const { container } = await showPage("/proposals");
    expect(container.querySelector(".alert-danger").textContent).toContain("Could not load proposals");

    await click(container.querySelector("button"));

    expect(container.querySelector("tbody").textContent).toContain("Jamie");
    expect(container.querySelector(".alert-danger")).toBeNull();
  });
});

describe("proposal review", () => {
  test("invalid links never send decisions", async () => {
    const fetch = mockRequests();
    const { container } = await showPage(`${reviewPath}/maybe`);
    expect(container.textContent).toContain("This review link is invalid.");
    expect(fetch).not.toHaveBeenCalled();
  });

  test.each(["accept", "reject"])("shows an existing %s decision when the opposite link is opened", async (decision) => {
    mockRequests([409, {}], reviewStatus(decision));
    const linkDecision = decision === "accept" ? "reject" : "accept";
    const { container } = await showPage(`${reviewPath}/${linkDecision}`);
    expect(container.querySelector(".alert-warning").textContent).toContain("your earlier response stands");
    expect(container.querySelector("form")).toBeNull();
  });

  test.each(["accept", "reject"])("an existing %s follow-up shows a notice instead of a form", async (decision) => {
    mockRequests([409, {}], reviewStatus(decision, { feedback_recorded: true }));
    const { container } = await showPage(`${reviewPath}/${decision}`);
    expect(container.querySelector('[role="status"]').textContent).toContain("has already been recorded");
    expect(container.querySelector("form")).toBeNull();
  });

  test("an accepted link warns when the student is no longer available", async () => {
    mockRequests([200, {}], reviewStatus("accept", { is_matched: true }));
    const { container } = await showPage(`${reviewPath}/accept`);
    expect(container.querySelector(".alert-warning").textContent).toContain("Jamie is no longer looking");
  });

  test("a failed decision request shows a load error", async () => {
    mockRequests([500, {}]);
    const { container } = await showPage(`${reviewPath}/accept`);
    expect(container.querySelector(".alert-danger").textContent).toContain("Something went wrong");
    expect(container.querySelector("form")).toBeNull();
  });

  test.each([true, false])("a request settling after unmount stays hidden (success: %s)", async (success) => {
    const pending = deferredResponse();
    mockRequests(pending.promise, ...(success ? [reviewStatus("accept")] : []));
    const { container, root } = await showPage(`${reviewPath}/accept`);
    expect(container.textContent).toContain("Loading…");

    await act(async () => { root.unmount(); });
    roots.delete(root);
    await act(async () => { pending.resolve([success ? 200 : 500, {}]); });
    expect(container.textContent).toBe("");
  });

  test("requires a rating and saves zero with one request while pending", async () => {
    const pending = deferredResponse();
    const fetch = mockRequests([200, {}], reviewStatus("accept"), pending.promise);
    const { container } = await showPage(`${reviewPath}/accept`);
    const form = container.querySelector("form");
    const button = form.querySelector("button");
    const select = form.querySelector("select");
    expect(button.disabled).toBe(true);
    await act(async () => { form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });
    expect(fetch).toHaveBeenCalledTimes(2);

    await changeValue(select, "10", "change");
    expect(button.disabled).toBe(false);
    await changeValue(select, "", "change");
    expect(button.disabled).toBe(true);
    await changeValue(select, "0", "change");
    expect(button.disabled).toBe(false);
    await act(async () => {
      form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });

    expect(container.textContent).toContain("Saving…");
    expect(fetch).toHaveBeenCalledTimes(3);
    expect(JSON.parse(fetch.mock.calls.at(-1)[1].body)).toEqual({ match_rating: 0 });
    await act(async () => { pending.resolve([200, {}]); });
    expect(container.textContent).toContain("Thank you!");
  });

  test.each([true, false])("a stale rating refreshes the proposal (feedback saved: %s)", async (feedbackRecorded) => {
    const fetch = mockRequests(
      [409, {}], reviewStatus("accept"), [409, {}], reviewStatus("accept", { feedback_recorded: feedbackRecorded }),
    );
    const { container } = await showPage(`${reviewPath}/accept`);
    await changeValue(container.querySelector("select"), "8", "change");
    await click(container.querySelector('button[type="submit"]'));

    const methods = fetch.mock.calls.map(([, options]) => options.method ?? "GET");
    expect(methods).toEqual(["POST", "GET", "PATCH", "GET"]);
    if (feedbackRecorded) {
      expect(container.querySelector('[role="status"]').textContent).toContain("already been recorded");
      expect(container.querySelector("form")).toBeNull();
    } else {
      expect(container.querySelector(".alert-danger").textContent).toContain("Something went wrong");
      expect(container.querySelector("form")).not.toBeNull();
    }
  });

  test("declining requires a selected reason or a nonblank note", async () => {
    const fetch = mockRequests([200, {}], reviewStatus("reject"), [200, {}]);
    const { container } = await showPage(`${reviewPath}/reject`);
    const button = container.querySelector('button[type="submit"]');
    const note = container.querySelector('textarea[name="other"]');
    expect(button.disabled).toBe(true);

    for (const name of ["no_good_fit", "timezone_issue"]) {
      const checkbox = container.querySelector(`input[name="${name}"]`);
      await click(checkbox);
      expect(button.disabled).toBe(false);
      await click(checkbox);
      expect(button.disabled).toBe(true);
    }
    await changeValue(note, "  \n", "input");
    expect(button.disabled).toBe(true);
    await changeValue(note, "I can help with a different program.", "input");
    expect(button.disabled).toBe(false);
    await click(button);
    expect(JSON.parse(fetch.mock.calls.at(-1)[1].body).reason.other).toBe("I can help with a different program.");
  });

  test("a bandwidth decline requires a future date and clears it when unchecked", async () => {
    const fetch = mockRequests([200, {}], reviewStatus("reject"), [200, {}]);
    const { container } = await showPage(`${reviewPath}/reject`);
    const button = container.querySelector('button[type="submit"]');
    const checkbox = container.querySelector('input[name="no_bandwidth"]');
    const dateField = () => container.querySelector('input[type="date"]');
    await click(checkbox);
    expect(dateField().min).toBe("2030-01-15");
    expect(button.disabled).toBe(true);
    await changeValue(dateField(), "2030-01-14", "change");
    expect(button.disabled).toBe(true);
    await changeValue(dateField(), "2030-01-15", "change");
    expect(button.disabled).toBe(false);
    await click(checkbox);
    expect(dateField()).toBeNull();
    await click(checkbox);
    expect(dateField().value).toBe("");
    expect(button.disabled).toBe(true);
    await changeValue(dateField(), "2030-01-16", "change");
    await click(button);
    expect(JSON.parse(fetch.mock.calls.at(-1)[1].body)).toEqual({
      reason: { no_bandwidth: true, unavailable_until: "2030-01-16" },
    });
  });
});
