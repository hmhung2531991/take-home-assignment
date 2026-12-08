import { useRef, useState } from "react";

const ACCEPT = "accept";
const REJECT = "reject";

export function FeedbackForm({ response, onSubmit, minimumAvailabilityDate }) {
  const [loading, setLoading] = useState(false);
  const submitting = useRef(false);
  const [error, setError] = useState(false);
  const [responseRecorded, setResponseRecorded] = useState(false);
  const [reason, setReason] = useState({});
  const [matchRating, setMatchRating] = useState(undefined);
  const hasDeclineReason = Boolean(
    reason.no_good_fit || reason.no_bandwidth || reason.timezone_issue || reason.other?.trim()
  );
  const invalidAvailabilityDate = reason.no_bandwidth && (
    !reason.unavailable_until || reason.unavailable_until < minimumAvailabilityDate
  );
  const canSubmit =
    response === ACCEPT ? matchRating !== undefined : hasDeclineReason && !invalidAvailabilityDate;

  const handleReasonChange = (event) => {
    const { name, value, checked, type } = event.target;
    setReason((currentReason) => {
      const nextReason = { ...currentReason, [name]: type === "checkbox" ? checked : value };
      if (name === "no_bandwidth" && !checked) {
        delete nextReason.unavailable_until;
      }
      return nextReason;
    });
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    if (!canSubmit || submitting.current) return;
    submitting.current = true;
    setLoading(true);
    setError(false);

    // Only send the follow-up that belongs to the recorded decision.
    const payload =
      response === ACCEPT ? { matchRating } : { reason };

    onSubmit(payload)
      .then(() => setResponseRecorded(true))
      .catch(() => setError(true))
      .finally(() => {
        submitting.current = false;
        setLoading(false);
      });
  };

  return (
    <>
      {loading && <p>Saving…</p>}
      {error && (
        <div className="alert alert-danger">
          Something went wrong. Please contact us at mentors@example.com.
        </div>
      )}
      {responseRecorded && <p>Thank you!</p>}
      {!loading && !responseRecorded && (
        <form onSubmit={handleSubmit} className="feedback-form">
          {response === ACCEPT && (
            <MatchRatingField matchRating={matchRating} setMatchRating={setMatchRating} />
          )}
          {response === REJECT && (
            <RejectFormFields
              reason={reason}
              handleReasonChange={handleReasonChange}
              minimumAvailabilityDate={minimumAvailabilityDate}
            />
          )}
          <button type="submit" className="button" disabled={!canSubmit}>
            Submit
          </button>
        </form>
      )}
    </>
  );
}

function RejectFormFields({ reason, handleReasonChange, minimumAvailabilityDate }) {
  return (
    <>
      <p>Please select at least one reason or enter a note below.</p>
      <label className="check">
        <input
          type="checkbox"
          name="no_good_fit"
          checked={Boolean(reason.no_good_fit)}
          onChange={handleReasonChange}
        />
        Student did not seem like a good fit for me
      </label>
      <label className="check">
        <input
          type="checkbox"
          name="no_bandwidth"
          checked={Boolean(reason.no_bandwidth)}
          onChange={handleReasonChange}
        />
        I do not have the bandwidth during that time frame
      </label>
      <label className="check">
        <input
          type="checkbox"
          name="timezone_issue"
          checked={Boolean(reason.timezone_issue)}
          onChange={handleReasonChange}
        />
        The student&apos;s timezone would make scheduling sessions hard
      </label>
      {reason.no_bandwidth && (
        <label className="field">
          When will you have more bandwidth to mentor? (Choose a future date)
          <input
            type="date"
            name="unavailable_until"
            required
            min={minimumAvailabilityDate}
            value={reason.unavailable_until || ""}
            onChange={handleReasonChange}
          />
        </label>
      )}
      <label className="field">
        Any other things we should know?
        <textarea name="other" rows={4} value={reason.other || ""} onChange={handleReasonChange} />
      </label>
    </>
  );
}

function MatchRatingField({ matchRating, setMatchRating }) {
  return (
    <label className="field">
      We are constantly improving how we match students to mentors. On a scale of 0–10, how would you
      rate this match?
      <select
        required
        value={matchRating ?? ""}
        onChange={(event) => {
          const value = event.target.value;
          setMatchRating(value === "" ? undefined : Number(value));
        }}
      >
        <option value="">Select…</option>
        {Array.from({ length: 11 }, (_, index) => (
          <option key={index} value={index}>
            {index}
          </option>
        ))}
      </select>
    </label>
  );
}
