import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";

import * as api from "../api";
import { FeedbackForm } from "./MatchingFeedbackForm";

export function ReviewStudent() {
  const { uuid, decision } = useParams();
  if (decision !== "accept" && decision !== "reject") {
    return <div className="panel">This review link is invalid.</div>;
  }

  return <ProposalReview key={`${uuid}/${decision}`} uuid={uuid} decision={decision} />;
}

function ProposalReview({ uuid, decision }) {
  const [proposal, setProposal] = useState(null);
  const [loadFailed, setLoadFailed] = useState(false);

  useEffect(() => {
    let ignore = false;
    api
      .openProposalReview(uuid, decision)
      .then((data) => {
        if (!ignore) setProposal(data);
      })
      .catch(() => {
        if (!ignore) setLoadFailed(true);
      });

    return () => {
      ignore = true;
    };
  }, [uuid, decision]);

  const response = proposal?.response_value;
  const changedMind = response && response !== decision;
  const showFollowUp = response === decision;

  async function submitFeedback(payload) {
    const latest = await api.saveProposalFeedback(uuid, payload);
    if (!latest) return;

    setProposal(latest);
    if (!latest.feedback_recorded && latest.response_value === decision) {
      throw new Error("Feedback was not recorded");
    }
  }

  return (
    <div className="panel">
      {!proposal && !loadFailed && <p>Loading…</p>}
      {loadFailed && (
        <div className="alert alert-danger">
          Something went wrong. Please contact us at mentors@example.com.
        </div>
      )}
      {changedMind && (
        <div className="alert alert-warning">
          You already {response === "accept" ? "accepted" : "declined"} this student, so your
          earlier response stands. Please contact us at mentors@example.com if you want to change it.
        </div>
      )}
      {showFollowUp && response === "accept" && !proposal.is_matched && (
        <div className="alert alert-success">Your response has been recorded.</div>
      )}
      {response === "accept" && proposal.is_matched && (
        <div className="alert alert-warning">
          Thank you for your interest! {proposal.student_name} is no longer looking for a mentor, so we will
          be on the lookout for another stellar student for you!
        </div>
      )}
      {showFollowUp && proposal.feedback_recorded && (
        <p role="status">
          {response === "accept"
            ? "Your match rating has already been recorded."
            : "Your decline feedback has already been recorded."}
        </p>
      )}
      {showFollowUp && !proposal.feedback_recorded && (
        <FeedbackForm
          response={response}
          onSubmit={submitFeedback}
          minimumAvailabilityDate={proposal.minimum_availability_date}
        />
      )}
    </div>
  );
}
