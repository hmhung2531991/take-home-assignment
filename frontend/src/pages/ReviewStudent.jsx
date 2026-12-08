import { useEffect, useState } from "react";
import { useLocation, useParams } from "react-router-dom";

import * as api from "../api";
import { FeedbackForm } from "./MatchingFeedbackForm";

export function ReviewStudent() {
  const { uuid } = useParams();
  const { pathname } = useLocation();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  const [responseRecorded, setResponseRecorded] = useState(false);
  const [feedbackRecorded, setFeedbackRecorded] = useState(false);
  const [minimumAvailabilityDate, setMinimumAvailabilityDate] = useState("");
  const [isMatched, setIsMatched] = useState(false);
  const [studentName, setStudentName] = useState("The student");

  // What the mentor clicked in the email. The stored decision may differ (e.g. they
  // accepted earlier and are now opening the decline link), so the follow-up form
  // is driven by storedResponse from the server, never by the URL.
  const decision = pathname.endsWith("/accept") ? "accept" : "reject";
  const [storedResponse, setStoredResponse] = useState(null);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError(false);
    setResponseRecorded(false);
    api
      .updateReviewStudent(uuid, { response: decision })
      .catch((err) => {
        if (err.response?.data?.error !== "Response already recorded") {
          throw err;
        }
      })
      // Read status only after the write settled, so response_value is authoritative.
      .then(() => api.getProposalActive(uuid))
      .then(({ data }) => {
        if (ignore) return;
        setIsMatched(data.is_matched);
        setStudentName(data.student_name);
        setStoredResponse(data.response_value);
        setFeedbackRecorded(data.feedback_recorded);
        setMinimumAvailabilityDate(data.minimum_availability_date);
        setResponseRecorded(true);
      })
      .catch(() => {
        if (!ignore) setError(true);
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });

    return () => {
      ignore = true;
    };
  }, [uuid, decision]);

  const response = storedResponse;
  const changedMind = responseRecorded && storedResponse && storedResponse !== decision;
  const showFollowUp = responseRecorded && !loading && !error && response === decision;

  return (
    <div className="panel">
      {loading && <p>Loading…</p>}
      {error && (
        <div className="alert alert-danger">
          Something went wrong. Please contact us at mentors@example.com.
        </div>
      )}
      {changedMind && (
        <div className="alert alert-warning">
          You already {storedResponse === "accept" ? "accepted" : "declined"} this student, so your
          earlier response stands. Please contact us at mentors@example.com if you want to change it.
        </div>
      )}
      {responseRecorded && !changedMind && response === "accept" && !isMatched && (
        <div className="alert alert-success">Your response has been recorded.</div>
      )}
      {responseRecorded && response === "accept" && isMatched && (
        <div className="alert alert-warning">
          Thank you for your interest! {studentName} is no longer looking for a mentor, so we will
          be on the lookout for another stellar student for you!
        </div>
      )}
      {showFollowUp && feedbackRecorded && (
        <p role="status">
          {response === "accept"
            ? "Your match rating has already been recorded."
            : "Your decline feedback has already been recorded."}
        </p>
      )}
      {showFollowUp && !feedbackRecorded && (
        <FeedbackForm
          uuid={uuid}
          response={response}
          updateResponse={api.partialUpdateReviewStudent}
          minimumAvailabilityDate={minimumAvailabilityDate}
        />
      )}
    </div>
  );
}
