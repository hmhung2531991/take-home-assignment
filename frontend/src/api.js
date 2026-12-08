const API_BASE = "/api";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const error = new Error("Request failed");
    error.response = { data, status: response.status };
    throw error;
  }

  return { data };
}

const getProposalActive = (uuid) => request(`/proposal-active/${uuid}/`);

export async function openProposalReview(uuid, decision) {
  try {
    await request(`/review-student/${uuid}/`, {
      method: "POST",
      body: JSON.stringify({ response: decision }),
    });
  } catch (error) {
    if (error.response?.status !== 409) throw error;
  }

  const { data } = await getProposalActive(uuid);
  return data;
}

export async function saveProposalFeedback(uuid, { reason, matchRating }) {
  try {
    await request(`/review-student/${uuid}/`, {
      method: "PATCH",
      body: JSON.stringify({ reason, match_rating: matchRating }),
    });
    return null;
  } catch (error) {
    if (error.response?.status !== 409) throw error;

    const { data } = await getProposalActive(uuid);
    return data;
  }
}

export const listOutbox = () => request("/outbox/");

export const listProposals = () => request("/proposals/");
