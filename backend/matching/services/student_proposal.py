from datetime import date, timedelta
from typing import Literal

from django.utils import timezone

from matching.models import Mentor, MentorRequest, StudentProposal


class ProposalResponseError(Exception):
    """Raised when a write would leave the proposal response in an inconsistent state."""


class ProposalResponseConflict(ProposalResponseError):
    """Raised when the decision or feedback has changed since it was read."""


class StudentProposalService:
    @staticmethod
    def minimum_availability_date() -> date:
        return timezone.localdate() + timedelta(days=1)

    @staticmethod
    def create(mentor_request: MentorRequest, mentor: Mentor) -> StudentProposal:
        return StudentProposal.objects.create(mentor_request=mentor_request, mentor=mentor)

    @staticmethod
    def get_by_uuid(proposal_uuid: str) -> StudentProposal | None:
        return StudentProposal.objects.filter(uuid=proposal_uuid).first()

    @staticmethod
    def update_response(
        student_proposal: StudentProposal,
        response: Literal[StudentProposal.ACCEPT] | Literal[StudentProposal.REJECT],
    ) -> None:
        if student_proposal.answered():
            raise ProposalResponseConflict("Response already recorded")

        StudentProposalService._save_if_unchanged(
            student_proposal,
            {"recorded_at": timezone.now().isoformat(), "value": response},
            "Response already recorded",
        )

    @staticmethod
    def update_reason_and_rating(student_proposal: StudentProposal, reason, rating) -> None:
        """Record the follow-up for the decision that is actually stored.

        Decline reasons belong only to rejected proposals and the match rating only to
        accepted ones. The conditional write verifies that the response used for
        validation is still current.
        """
        if not student_proposal.answered():
            raise ProposalResponseError("No response recorded yet")

        response = student_proposal.response.copy()
        if student_proposal.accepted:
            if reason:
                raise ProposalResponseError("Decline reason not allowed for an accepted proposal")
            if "match_rating" in response:
                raise ProposalResponseConflict("Match rating already recorded")
            if rating is None:
                raise ProposalResponseError("Match rating is required")
            if type(rating) is not int or not 0 <= rating <= 10:
                raise ProposalResponseError("Match rating must be an integer between 0 and 10")
            response["match_rating"] = rating
        elif student_proposal.rejected:
            if rating is not None:
                raise ProposalResponseError("Match rating not allowed for a rejected proposal")
            if "reason" in response:
                raise ProposalResponseConflict("Reason already recorded")
            StudentProposalService._validate_decline_reason(reason)
            response["reason"] = reason
        else:
            raise ProposalResponseError("Unsupported stored response")

        StudentProposalService._save_if_unchanged(
            student_proposal, response, "Proposal response changed while saving feedback"
        )

    @staticmethod
    def _save_if_unchanged(student_proposal: StudentProposal, response: dict, conflict_message: str) -> None:
        # Compare and write in one SQL statement, including on SQLite.
        updated_at = timezone.now()
        updated = StudentProposal.objects.filter(
            pk=student_proposal.pk, response=student_proposal.response
        ).update(response=response, updated_at=updated_at)
        if not updated:
            raise ProposalResponseConflict(conflict_message)

        student_proposal.response = response
        student_proposal.updated_at = updated_at

    @staticmethod
    def _validate_decline_reason(reason) -> None:
        if reason is None:
            reason = {}
        if not isinstance(reason, dict):
            raise ProposalResponseError("Reason must be an object")

        selected_reason = any(
            reason.get(key) is True for key in ("no_good_fit", "no_bandwidth", "timezone_issue")
        )
        note = reason.get("other")
        if not selected_reason and not (isinstance(note, str) and note.strip()):
            raise ProposalResponseError("Select a decline reason or enter a note")

        if reason.get("no_bandwidth") is not True:
            return

        unavailable_until = reason.get("unavailable_until")
        if not unavailable_until:
            raise ProposalResponseError("Availability date is required when declining for lack of bandwidth")
        try:
            availability_date = date.fromisoformat(unavailable_until)
        except (TypeError, ValueError):
            raise ProposalResponseError("Availability date must be a valid ISO date") from None
        if availability_date < StudentProposalService.minimum_availability_date():
            raise ProposalResponseError("Availability date must be after today")
