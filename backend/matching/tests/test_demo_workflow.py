from importlib import import_module
from io import StringIO
from json import dumps

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from matching.models import Mentor, MentorRequest, OutboxMessage, StudentProposal
from matching.services.student_proposal import StudentProposalService


class EntrypointTestCase(SimpleTestCase):
    def test_management_and_wsgi_entrypoints_are_importable(self):
        self.assertTrue(callable(import_module("manage").main))
        self.assertTrue(callable(import_module("config.wsgi").application))


class DemoWorkflowTestCase(TestCase):
    def seed_demo(self):
        output = StringIO()
        call_command("seed_proposal", stdout=output)
        return StudentProposal.objects.get(), output.getvalue()

    def test_reseeding_replaces_demo_records_and_prints_new_links(self):
        previous, _ = self.seed_demo()
        current, output = self.seed_demo()

        self.assertNotEqual(current.uuid, previous.uuid)
        self.assertEqual(Mentor.objects.count(), 1)
        self.assertEqual(MentorRequest.objects.count(), 1)
        self.assertEqual(OutboxMessage.objects.count(), 1)
        self.assertIn(current.yes_url, output)
        self.assertIn(current.no_url, output)

    def test_demo_proposal_and_email_are_visible_through_the_api(self):
        proposal, _ = self.seed_demo()
        proposals = self.client.get("/api/proposals/").json()
        messages = self.client.get("/api/outbox/").json()

        self.assertEqual(proposals[0]["uuid"], str(proposal.uuid))
        self.assertEqual(proposals[0]["response"], {})
        self.assertEqual(messages[0]["recipient"], proposal.mentor.email)
        self.assertIn(proposal.yes_url, messages[0]["body"])
        self.assertIn(proposal.no_url, messages[0]["body"])

    def test_admin_lists_the_proposal_and_its_decision(self):
        proposal, _ = self.seed_demo()
        user = get_user_model().objects.create_superuser("admin", "admin@example.com", "test-password")
        self.client.force_login(user)
        url = reverse("admin:matching_studentproposal_changelist")

        pending = self.client.get(url)
        self.assertContains(pending, proposal.mentor_request.student_name)
        self.assertContains(pending, "—")

        proposal.response = {"value": StudentProposal.ACCEPT}
        proposal.save(update_fields=["response"])
        self.assertContains(self.client.get(url), ">accept</td>")

    def test_admin_cannot_edit_stored_proposal_feedback(self):
        proposal, _ = self.seed_demo()
        StudentProposalService.update_response(proposal, StudentProposal.ACCEPT)
        recorded_response = proposal.response.copy()
        user = get_user_model().objects.create_superuser("admin", "admin@example.com", "test-password")
        self.client.force_login(user)
        url = reverse("admin:matching_studentproposal_change", args=[proposal.pk])

        self.assertNotContains(self.client.get(url), 'name="response"')
        result = self.client.post(
            url,
            {
                "mentor": proposal.mentor_id,
                "mentor_request": proposal.mentor_request_id,
                "response": dumps({**recorded_response, "reason": {"no_good_fit": True}}),
                "_save": "Save",
            },
        )

        self.assertEqual(result.status_code, 302)
        proposal.refresh_from_db()
        self.assertEqual(proposal.response, recorded_response)

    def test_display_labels_identify_demo_records(self):
        proposal, _ = self.seed_demo()
        message = OutboxMessage.objects.get()

        self.assertEqual(str(proposal.mentor), "Alex Mentor")
        self.assertEqual(str(proposal.mentor_request), "Jamie Student (matching)")
        self.assertEqual(str(proposal), f"Proposal {proposal.uuid} → Alex Mentor (pending)")
        self.assertEqual(str(message), "Student proposal: Jamie Student → alex.mentor@example.com")
