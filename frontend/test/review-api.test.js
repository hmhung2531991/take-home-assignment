import assert from "node:assert/strict";
import { afterEach, test, vi } from "vitest";

import { openProposalReview, saveProposalFeedback } from "../src/api.js";

const uuid = "proposal-uuid";
const reviewUrl = `/api/review-student/${uuid}/`;
const statusUrl = `/api/proposal-active/${uuid}/`;

function mockFetch(t, ...replies) {
  const requests = [];
  vi.stubGlobal("fetch", async (url, { method = "GET", body } = {}) => {
    requests.push({ url, method, body: body ? JSON.parse(body) : undefined });
    assert.ok(replies.length, `Unexpected request to ${url}`);
    const [status, data] = replies.shift();
    return {
      status,
      ok: status >= 200 && status < 300,
      json: async () => {
        if (data instanceof Error) throw data;
        return data;
      },
    };
  });
  t.onTestFinished(() => {
    assert.equal(replies.length, 0, "All expected requests should be made");
  });
  return requests;
}

afterEach(() => vi.unstubAllGlobals());

test("opening a review records the decision before loading follow-up status", async (t) => {
  const proposal = { response_value: "accept", feedback_recorded: false };
  const requests = mockFetch(t, [200, { success: true }], [200, proposal]);

  assert.deepEqual(await openProposalReview(uuid, "accept"), proposal);
  assert.deepEqual(requests, [
    { url: reviewUrl, method: "POST", body: { response: "accept" } },
    { url: statusUrl, method: "GET", body: undefined },
  ]);
});

test("a decision conflict loads the saved decision instead of using the link", async (t) => {
  const proposal = { response_value: "accept", feedback_recorded: false };
  const requests = mockFetch(t, [409, { error: "Response already recorded" }], [200, proposal]);

  assert.deepEqual(await openProposalReview(uuid, "reject"), proposal);
  assert.deepEqual(requests, [
    { url: reviewUrl, method: "POST", body: { response: "reject" } },
    { url: statusUrl, method: "GET", body: undefined },
  ]);
});

test("saving a rating of zero sends one PATCH without reloading", async (t) => {
  const requests = mockFetch(t, [200, { success: true }]);

  assert.equal(await saveProposalFeedback(uuid, { matchRating: 0 }), null);
  assert.deepEqual(requests, [{ url: reviewUrl, method: "PATCH", body: { match_rating: 0 } }]);
});

test("a feedback conflict reloads the saved feedback status without resubmitting", async (t) => {
  const proposal = { response_value: "accept", feedback_recorded: true };
  const requests = mockFetch(t, [409, { error: "Match rating already recorded" }], [200, proposal]);

  assert.deepEqual(await saveProposalFeedback(uuid, { matchRating: 8 }), proposal);
  assert.deepEqual(requests, [
    { url: reviewUrl, method: "PATCH", body: { match_rating: 8 } },
    { url: statusUrl, method: "GET", body: undefined },
  ]);
});

test("feedback validation errors are surfaced without a status refresh", async (t) => {
  const requests = mockFetch(t, [400, { error: "Match rating is required" }]);

  await assert.rejects(saveProposalFeedback(uuid, {}), {
    response: { status: 400, data: { error: "Match rating is required" } },
  });
  assert.deepEqual(requests, [{ url: reviewUrl, method: "PATCH", body: {} }]);
});

test("opening a review surfaces a server error with a non-JSON body", async (t) => {
  const requests = mockFetch(t, [500, new SyntaxError("Not JSON")]);

  await assert.rejects(openProposalReview(uuid, "accept"), { response: { status: 500, data: null } });
  assert.deepEqual(requests, [{ url: reviewUrl, method: "POST", body: { response: "accept" } }]);
});
