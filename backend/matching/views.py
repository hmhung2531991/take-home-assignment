from collections.abc import Mapping

from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.response import Response

from matching.models import OutboxMessage, StudentProposal
from matching.services.student_proposal import (
    ProposalResponseConflict,
    ProposalResponseError,
    StudentProposalService,
)


@api_view(["POST", "PATCH"])
@authentication_classes([])
@permission_classes([])
def review_student(request, current):
    student_proposal: StudentProposal | None = StudentProposalService.get_by_uuid(current)

    if not student_proposal:
        return Response({"error": "Student proposal not found"}, status=status.HTTP_400_BAD_REQUEST)

    payload = request.data
    if not isinstance(payload, Mapping):
        return Response({"error": "Request body must be an object"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        if request.method == "POST":
            response = payload.get("response")

            if response is None or response == "":
                return Response({"error": "Missing response"}, status=status.HTTP_400_BAD_REQUEST)

            if response not in (StudentProposal.ACCEPT, StudentProposal.REJECT):
                return Response({"error": "Unsupported response"}, status=status.HTTP_400_BAD_REQUEST)

            StudentProposalService.update_response(student_proposal, response)
            return Response({"message": "Response recorded", "success": True})

        reason = payload.get("reason")
        match_rating = payload.get("match_rating")
        StudentProposalService.update_reason_and_rating(student_proposal, reason, match_rating)
        return Response({"message": "Feedback recorded", "success": True})
    except ProposalResponseConflict as error:
        return Response({"error": str(error)}, status=status.HTTP_409_CONFLICT)
    except ProposalResponseError as error:
        return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def get_proposal_active(request, student_proposal_uuid):
    student_proposal = StudentProposalService.get_by_uuid(student_proposal_uuid)

    if not student_proposal:
        return Response({"error": "Student proposal not found"}, status=status.HTTP_404_NOT_FOUND)

    mentor_request = student_proposal.mentor_request

    return Response(
        {
            "is_matched": mentor_request.is_closed_for_proposals,
            "student_name": mentor_request.student_name,
            "response_value": student_proposal.response.get("value"),
            "feedback_recorded": (
                (student_proposal.accepted and "match_rating" in student_proposal.response)
                or (student_proposal.rejected and "reason" in student_proposal.response)
            ),
            "minimum_availability_date": StudentProposalService.minimum_availability_date().isoformat(),
        }
    )


@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def list_proposals(request):
    proposals = StudentProposal.objects.select_related("mentor", "mentor_request").order_by("-created_at")
    return Response(
        [
            {
                "uuid": str(proposal.uuid),
                "mentor_name": proposal.mentor.name,
                "student_name": proposal.mentor_request.student_name,
                "response": proposal.response,
                "yes_url": proposal.yes_url,
                "no_url": proposal.no_url,
            }
            for proposal in proposals
        ]
    )


@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def list_outbox(request):
    messages = OutboxMessage.objects.order_by("-created_at")
    return Response(
        [
            {
                "id": message.id,
                "subject": message.subject,
                "recipient": message.recipient,
                "body": message.body,
                "created_at": message.created_at.isoformat(),
            }
            for message in messages
        ]
    )
