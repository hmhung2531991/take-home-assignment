from datetime import timedelta
from uuid import uuid4

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from matching.models import Mentor, MentorRequest, StudentProposal
from matching.services.student_proposal import StudentProposalService


class ReviewStudentPostTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.mentor = Mentor.objects.create(name="Alex", email="alex@example.com")
        self.mentor_request = MentorRequest.objects.create(student_name="Jamie")
        self.proposal = StudentProposal.objects.create(mentor=self.mentor, mentor_request=self.mentor_request)

    def test_records_accept_response(self):
        response = self.client.post(
            f"/api/review-student/{self.proposal.uuid}/",
            {"response": StudentProposal.ACCEPT},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response["value"], StudentProposal.ACCEPT)

    def test_records_reject_response(self):
        response = self.client.post(
            f"/api/review-student/{self.proposal.uuid}/",
            {"response": StudentProposal.REJECT},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response["value"], StudentProposal.REJECT)

    def test_rejects_missing_and_unsupported_decisions(self):
        url = f"/api/review-student/{self.proposal.uuid}/"
        cases = (
            ({}, "Missing response"),
            ({"response": ""}, "Missing response"),
            ({"response": "maybe"}, "Unsupported response"),
            ({"response": ["accept"]}, "Unsupported response"),
        )
        for payload, error in cases:
            with self.subTest(payload=payload):
                response = self.client.post(url, payload, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data["error"], error)

        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response, {})

    def test_review_requires_a_json_object_body(self):
        url = f"/api/review-student/{self.proposal.uuid}/"
        for send in (self.client.post, self.client.patch):
            with self.subTest(method=send.__name__):
                response = send(url, ["accept"], format="json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data["error"], "Request body must be an object")

        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response, {})

    def test_unknown_proposal_cannot_be_reviewed(self):
        url = f"/api/review-student/{uuid4()}/"
        cases = ((self.client.post, {"response": "accept"}), (self.client.patch, {"match_rating": 8}))
        for send, payload in cases:
            with self.subTest(method=send.__name__):
                response = send(url, payload, format="json")
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.data["error"], "Student proposal not found")

    def test_review_rejects_get_requests(self):
        response = self.client.get(f"/api/review-student/{self.proposal.uuid}/")
        self.assertEqual(response.status_code, 405)

    def test_rejects_second_response(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.ACCEPT)

        response = self.client.post(
            f"/api/review-student/{self.proposal.uuid}/",
            {"response": StudentProposal.REJECT},
            format="json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["error"], "Response already recorded")


class ReviewStudentPatchTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.mentor = Mentor.objects.create(name="Alex", email="alex@example.com")
        self.mentor_request = MentorRequest.objects.create(student_name="Jamie")
        self.proposal = StudentProposal.objects.create(mentor=self.mentor, mentor_request=self.mentor_request)
        StudentProposalService.update_response(self.proposal, StudentProposal.REJECT)

    def test_records_decline_reason(self):
        response = self.client.patch(
            f"/api/review-student/{self.proposal.uuid}/",
            {"reason": {"no_good_fit": True}},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"message": "Feedback recorded", "success": True})
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response["reason"], {"no_good_fit": True})
        self.assertNotIn("match_rating", self.proposal.response)

    def test_rejects_second_reason(self):
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.client.patch(
            f"/api/review-student/{self.proposal.uuid}/",
            {"reason": {"no_bandwidth": True, "unavailable_until": tomorrow}},
            format="json",
        )

        response = self.client.patch(
            f"/api/review-student/{self.proposal.uuid}/",
            {"reason": {"timezone_issue": True}},
            format="json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["error"], "Reason already recorded")


class ProposalActiveTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.mentor = Mentor.objects.create(name="Alex", email="alex@example.com")
        self.mentor_request = MentorRequest.objects.create(student_name="Jamie")
        self.proposal = StudentProposal.objects.create(mentor=self.mentor, mentor_request=self.mentor_request)

    def test_returns_student_and_open_status(self):
        response = self.client.get(f"/api/proposal-active/{self.proposal.uuid}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["student_name"], "Jamie")
        self.assertFalse(response.data["is_matched"])
        self.assertIsNone(response.data["response_value"])

    def test_unknown_proposal_is_not_found(self):
        response = self.client.get(f"/api/proposal-active/{uuid4()}/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["error"], "Student proposal not found")

    def test_matched_student_is_closed_for_proposals(self):
        self.mentor_request.status = MentorRequest.MATCHED
        self.mentor_request.save(update_fields=["status"])

        response = self.client.get(f"/api/proposal-active/{self.proposal.uuid}/")

        self.assertTrue(response.data["is_matched"])
