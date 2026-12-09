from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from matching.models import Mentor, MentorRequest, StudentProposal
from matching.services.student_proposal import StudentProposalService


class ResponseConsistencyTestCase(TestCase):
    """An accepted proposal must never carry decline reasons, and vice versa."""

    def setUp(self):
        self.client = APIClient()
        self.mentor = Mentor.objects.create(name="Alex", email="alex@example.com")
        self.mentor_request = MentorRequest.objects.create(student_name="Jamie")
        self.proposal = StudentProposal.objects.create(mentor=self.mentor, mentor_request=self.mentor_request)
        self.url = f"/api/review-student/{self.proposal.uuid}/"

    def test_accept_then_decline_link_then_reason_is_rejected(self):
        """Reproduces the ops report: mentor accepts, later opens the decline link and submits reasons."""
        self.client.post(self.url, {"response": StudentProposal.ACCEPT}, format="json")
        second = self.client.post(self.url, {"response": StudentProposal.REJECT}, format="json")
        self.assertEqual(second.status_code, 409)

        response = self.client.patch(self.url, {"reason": {"no_good_fit": True}}, format="json")

        self.assertEqual(response.status_code, 400)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response["value"], StudentProposal.ACCEPT)
        self.assertNotIn("reason", self.proposal.response)

    def test_reason_rejected_when_accepted(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.ACCEPT)

        response = self.client.patch(self.url, {"reason": {"no_bandwidth": True}, "match_rating": 8}, format="json")

        self.assertEqual(response.status_code, 400)
        self.proposal.refresh_from_db()
        self.assertNotIn("reason", self.proposal.response)
        self.assertNotIn("match_rating", self.proposal.response)

    def test_match_rating_rejected_when_rejected(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.REJECT)

        response = self.client.patch(self.url, {"match_rating": 7}, format="json")

        self.assertEqual(response.status_code, 400)
        self.proposal.refresh_from_db()
        self.assertNotIn("match_rating", self.proposal.response)

    def test_follow_up_rejected_before_any_response(self):
        response = self.client.patch(self.url, {"reason": {"no_good_fit": True}}, format="json")

        self.assertEqual(response.status_code, 400)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response, {})

    def test_feedback_rejects_an_unknown_stored_decision(self):
        self.proposal.response = {"value": "unknown"}
        self.proposal.save(update_fields=["response"])

        response = self.client.patch(self.url, {"match_rating": 8}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"], "Unsupported stored response")

    def test_decline_feedback_reason_must_be_an_object(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.REJECT)

        response = self.client.patch(self.url, {"reason": "No time"}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"], "Reason must be an object")

    def test_accept_records_match_rating(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.ACCEPT)

        response = self.client.patch(self.url, {"reason": {}, "match_rating": 9}, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"message": "Feedback recorded", "success": True})
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response["match_rating"], 9)
        self.assertNotIn("reason", self.proposal.response)

    def test_accept_feedback_requires_a_match_rating(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.ACCEPT)

        response = self.client.patch(self.url, {}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"], "Match rating is required")
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response["value"], StudentProposal.ACCEPT)
        self.assertNotIn("match_rating", self.proposal.response)

    def test_match_rating_cannot_be_overwritten(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.ACCEPT)
        self.client.patch(self.url, {"match_rating": 9}, format="json")

        response = self.client.patch(self.url, {"match_rating": 1}, format="json")

        self.assertEqual(response.status_code, 409)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response["match_rating"], 9)

    def test_match_rating_out_of_range_rejected(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.ACCEPT)

        for bad in (11, -1, "10", 5.5, True):
            response = self.client.patch(self.url, {"match_rating": bad}, format="json")
            self.assertEqual(response.status_code, 400, bad)

    def test_proposal_active_returns_stored_value(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.ACCEPT)

        response = self.client.get(f"/api/proposal-active/{self.proposal.uuid}/")

        self.assertEqual(response.data["response_value"], StudentProposal.ACCEPT)
        self.assertFalse(response.data["feedback_recorded"])
        self.assertEqual(
            response.data["minimum_availability_date"], (timezone.localdate() + timedelta(days=1)).isoformat()
        )

    def test_proposal_active_reports_zero_rating_as_recorded(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.ACCEPT)
        feedback = self.client.patch(self.url, {"match_rating": 0}, format="json")
        self.assertEqual(feedback.status_code, 200)

        response = self.client.get(f"/api/proposal-active/{self.proposal.uuid}/")

        self.assertTrue(response.data["feedback_recorded"])

    def test_proposal_active_reports_saved_decline_feedback(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.REJECT)
        feedback = self.client.patch(self.url, {"reason": {"no_good_fit": True}}, format="json")
        self.assertEqual(feedback.status_code, 200)

        response = self.client.get(f"/api/proposal-active/{self.proposal.uuid}/")

        self.assertTrue(response.data["feedback_recorded"])

    def test_decline_feedback_requires_a_selected_reason_or_nonblank_note(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.REJECT)
        invalid_reasons = (None, {}, {"no_good_fit": False}, {"other": "  \t\n"})

        for reason in invalid_reasons:
            with self.subTest(reason=reason):
                response = self.client.patch(self.url, {"reason": reason}, format="json")

                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data["error"], "Select a decline reason or enter a note")
                self.proposal.refresh_from_db()
                self.assertNotIn("reason", self.proposal.response)

    def test_decline_feedback_accepts_a_note_without_a_selected_reason(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.REJECT)
        reason = {"other": "I can only mentor in a different program."}

        response = self.client.patch(self.url, {"reason": reason}, format="json")

        self.assertEqual(response.status_code, 200)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response["reason"], reason)

    def test_decline_for_lack_of_bandwidth_requires_an_availability_date(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.REJECT)

        for extra in ({}, {"unavailable_until": ""}, {"unavailable_until": "2030-02-30"}):
            with self.subTest(extra=extra):
                response = self.client.patch(
                    self.url, {"reason": {"no_bandwidth": True, **extra}}, format="json"
                )

                self.assertEqual(response.status_code, 400)
                self.proposal.refresh_from_db()
                self.assertNotIn("reason", self.proposal.response)

    def test_records_decline_for_lack_of_bandwidth_with_an_availability_date(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.REJECT)
        tomorrow = timezone.localdate() + timedelta(days=1)
        reason = {"no_bandwidth": True, "unavailable_until": tomorrow.isoformat()}

        response = self.client.patch(self.url, {"reason": reason}, format="json")

        self.assertEqual(response.status_code, 200)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response["reason"], reason)

    def test_decline_for_lack_of_bandwidth_rejects_today_and_past_dates(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.REJECT)
        today = timezone.localdate()

        for availability_date in (today, today - timedelta(days=1)):
            with self.subTest(availability_date=availability_date):
                response = self.client.patch(
                    self.url,
                    {"reason": {"no_bandwidth": True, "unavailable_until": availability_date.isoformat()}},
                    format="json",
                )

                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data["error"], "Availability date must be after today")
                self.proposal.refresh_from_db()
                self.assertNotIn("reason", self.proposal.response)
