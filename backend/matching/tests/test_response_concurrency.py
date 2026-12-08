from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import patch

from django.db import connections
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from matching.models import Mentor, MentorRequest, StudentProposal
from matching.services.student_proposal import StudentProposalService


class ResponseConcurrencyTestCase(TransactionTestCase):
    def setUp(self):
        mentor = Mentor.objects.create(name="Alex", email="alex@example.com")
        mentor_request = MentorRequest.objects.create(student_name="Jamie")
        self.proposal = StudentProposalService.create(mentor_request, mentor)
        self.url = f"/api/review-student/{self.proposal.uuid}/"

    def _submit_overlapping_requests(self, method, payloads, first_write):
        both_requests_ready = Barrier(2)
        first_write_finished = Event()
        save = StudentProposalService._save_if_unchanged
        first_key, first_value = first_write

        def save_in_order(proposal, response, conflict_message):
            # Both requests must read and validate before either writes. Order the
            # writes so the losing request reliably attempts to save its stale copy.
            both_requests_ready.wait(timeout=5)
            if response[first_key] == first_value:
                try:
                    return save(proposal, response, conflict_message)
                finally:
                    first_write_finished.set()
            if not first_write_finished.wait(timeout=5):
                raise AssertionError("The first request did not finish its write")
            return save(proposal, response, conflict_message)

        def submit(payload):
            try:
                client = APIClient()
                return getattr(client, method)(self.url, payload, format="json").status_code
            finally:
                connections.close_all()

        with patch.object(StudentProposalService, "_save_if_unchanged", side_effect=save_in_order):
            with ThreadPoolExecutor(max_workers=2) as executor:
                return list(executor.map(submit, payloads))

    def test_concurrent_decisions_preserve_the_first_write(self):
        statuses = self._submit_overlapping_requests(
            "post",
            [{"response": StudentProposal.ACCEPT}, {"response": StudentProposal.REJECT}],
            ("value", StudentProposal.ACCEPT),
        )

        self.assertEqual(statuses, [200, 409])
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response["value"], StudentProposal.ACCEPT)

    def test_concurrent_ratings_preserve_the_first_write(self):
        StudentProposalService.update_response(self.proposal, StudentProposal.ACCEPT)

        statuses = self._submit_overlapping_requests(
            "patch", [{"match_rating": 0}, {"match_rating": 8}], ("match_rating", 0)
        )

        self.assertEqual(statuses, [200, 409])
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.response["match_rating"], 0)
