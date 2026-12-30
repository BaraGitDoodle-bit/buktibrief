import unittest

from app.claims import check_premise, draft_extractive, verify_all
from app.pipeline import Brief
from app.sources import Source
from app.verifier import verify_claim

JAKARTA = Source(
    title="Jakarta", url="https://en.wikipedia.org/wiki/Jakarta", origin="wikipedia",
    text=("Jakarta is the capital and largest city of Indonesia. "
          "The city lies on the northwest coast of Java island. "
          "Jakarta was founded in 1527 as Jayakarta. "
          "The metropolitan area had a population of over 30 million people in 2020."))
MALAYSIA = Source(
    title="Kuala Lumpur", url="https://en.wikipedia.org/wiki/Kuala_Lumpur",
    origin="wikipedia",
    text=("Kuala Lumpur is the capital city of Malaysia. "
          "The city was founded in 1857 at the confluence of two rivers."))


class TestVerifier(unittest.TestCase):
    def test_supported_when_span_contains_claim(self):
        v = verify_claim("Jakarta is the capital and largest city of Indonesia",
                         "Jakarta is the capital and largest city of Indonesia.")
        self.assertEqual(v.status, "supported")

    def test_unsupported_when_span_unrelated(self):
        v = verify_claim("Jakarta is the capital of Malaysia",
                         "Kuala Lumpur is the capital city of Malaysia.")
        self.assertNotEqual(v.status, "supported")

    def test_number_mismatch_caught(self):
        v = verify_claim("Jakarta was founded in 1800",
                         "Jakarta was founded in 1527 as Jayakarta.")
        self.assertEqual(v.status, "unsupported")
        self.assertIn("1800", v.reason)

    def test_no_span_no_support(self):
        self.assertEqual(verify_claim("Anything at all", "").status, "unsupported")

    def test_negation_mismatch_contradicted(self):
        v = verify_claim("Jakarta is not the capital city of Indonesia",
                         "Jakarta is the capital city of Indonesia.")
        self.assertEqual(v.status, "contradicted")


class TestClaimBinding(unittest.TestCase):
    def test_extractive_claims_bound_to_span_and_url(self):
        claims = draft_extractive("What is the capital of Indonesia?", [JAKARTA, MALAYSIA])
        self.assertTrue(claims)
        for c in claims:
            self.assertEqual(c.span, c.text)          # extractive: claim IS the quote
            self.assertTrue(c.url.startswith("https://"))
            self.assertIn(c.span, JAKARTA.text + MALAYSIA.text)

    def test_verified_supported_claims_only_in_brief_body(self):
        claims = verify_all(draft_extractive("capital of Indonesia", [JAKARTA]))
        brief = Brief(run_id="t1", question="capital?", premise={"status": "supported",
                      "reason": ""}, claims=claims, sources=[], drafter="extractive")
        self.assertTrue(all(c.verdict.status == "supported" for c in brief.supported))


class TestTrapPremise(unittest.TestCase):
    def test_false_premise_flagged(self):
        p = check_premise("Why did Jakarta become the capital of Malaysia in 2020?",
                          [JAKARTA, MALAYSIA])
        self.assertEqual(p["status"], "unverified")

    def test_true_premise_supported(self):
        p = check_premise("Jakarta capital largest city Indonesia", [JAKARTA])
        self.assertEqual(p["status"], "supported")


class TestApprovalGate(unittest.TestCase):
    def test_export_blocked_until_approved(self):
        claims = verify_all(draft_extractive("capital Indonesia", [JAKARTA]))
        brief = Brief(run_id="t2", question="q", premise={"status": "supported",
                      "reason": ""}, claims=claims, sources=[], drafter="extractive")
        with self.assertRaises(PermissionError):
            brief.export_markdown()
        brief.status = "approved"
        self.assertIn("Verified claims", brief.export_markdown())


if __name__ == "__main__":
    unittest.main()


class TestPremiseFixes20261230(unittest.TestCase):
    """Eval misses q19/q02/q10/q07, fixed generally (see PROGRESS.md)."""

    def test_entity_cooccurrence_without_relation_term_flagged(self):
        # q19 shape: entities co-occur, presupposed relation term absent.
        nz = Source(title="New Zealand", url="https://example.org/nz",
                    origin="wikipedia",
                    text=("New Zealand and Australia have a strong relationship "
                          "and share a Trans-Tasman identity. "
                          "Australia is a country in Oceania near New Zealand."))
        p = check_premise("When did Australia become a province of New Zealand?",
                          [nz])
        self.assertEqual(p["status"], "unverified")
        self.assertIn("province", p["reason"])

    def test_fact_split_across_sentences_supported(self):
        # q02 shape: entity in one sentence, attribute in the next.
        eiffel = Source(title="Eiffel Tower", url="https://example.org/eiffel",
                        origin="wikipedia",
                        text=("The Eiffel Tower is a lattice tower in Paris, "
                              "France, designed by Gustave Eiffel. "
                              "The tower is 330 metres tall, about the same "
                              "height as an 81-storey building."))
        p = check_premise(
            "When was the Eiffel Tower completed and how tall is it?",
            [eiffel])
        self.assertEqual(p["status"], "supported")

    def test_synonym_known_called_supported(self):
        # q10 shape: "known as" in question, "called" in source.
        mars = Source(title="Mars", url="https://example.org/mars",
                      origin="wikipedia",
                      text=("Mars is often called the Red Planet because of "
                            "its reddish appearance from iron oxide dust."))
        p = check_premise("Which planet is known as the Red Planet and why?",
                          [mars])
        self.assertEqual(p["status"], "supported")

    def test_query_variants_include_phrase_and_content(self):
        from app.sources import query_variants
        variants = query_variants(
            "Which planet is known as the Red Planet and why?")
        self.assertIn("Red Planet", variants)
        self.assertTrue(any("planet" in v and "known" in v
                            for v in variants[1:]))


class TestOrderedRelation(unittest.TestCase):
    def test_reversed_relation_flagged(self):
        # q18 shape: evidence describes a different centre of revolution.
        src = Source(title="Heliocentrism", url="https://example.org/helio",
                     origin="wikipedia",
                     text=("This system postulated a Counter-Earth collinear "
                           "with Earth and a central fire. The Sun revolved "
                           "around the central fire once a year, and the "
                           "stars were stationary in the sky above."))
        p = check_premise(
            "Why does the Sun revolve around the Earth once a year?", [src])
        self.assertEqual(p["status"], "unverified")

    def test_generic_point_not_distinctive(self):
        src = Source(title="Pacific Ocean", url="https://example.org/pac",
                     origin="wikipedia",
                     text=("The Pacific Ocean is the largest and deepest of "
                           "Earth's five oceanic divisions by far."))
        p = check_premise(
            "What is the largest ocean on Earth and how deep is its "
            "deepest point?", [src])
        self.assertEqual(p["status"], "supported")


class TestEntityPhraseNotRelation(unittest.TestCase):
    def test_red_planet_phrase_not_ordered_relation(self):
        from app.claims import _ordered_relation_ok
        self.assertIsNone(_ordered_relation_ok(
            "Which planet is known as the Red Planet and why?",
            "red dwarfs and potentially habitable planets are common"))


class TestCheckpointResume(unittest.TestCase):
    """Track 01: judges stop the agent halfway; it must still finish."""

    def test_stop_after_retrieval_then_resume_finishes(self):
        from app.pipeline import resume_brief, run_brief
        partial = run_brief("What is the capital of Indonesia?",
                            sources=[JAKARTA], stop_after="retrieved")
        self.assertEqual(partial.stage, "retrieved")
        self.assertEqual(partial.status, "interrupted")
        with self.assertRaises(PermissionError):
            partial.export_markdown()
        done = resume_brief(partial.run_id)
        self.assertEqual(done.stage, "complete")
        self.assertTrue(done.resumed)
        self.assertGreater(len(done.supported), 0)
        # verifier gate intact after resume: export still needs approval
        with self.assertRaises(PermissionError):
            done.export_markdown()
        done.status = "approved"
        self.assertIn("Verified claims", done.export_markdown())

    def test_stop_after_drafted_resume_verifies(self):
        from app.pipeline import resume_brief, run_brief
        partial = run_brief("What is the capital of Indonesia?",
                            sources=[JAKARTA], stop_after="drafted")
        self.assertEqual(partial.stage, "drafted")
        self.assertTrue(all(c.verdict is None for c in partial.claims))
        done = resume_brief(partial.run_id)
        self.assertTrue(all(c.verdict is not None for c in done.claims))

    def test_resume_unknown_run_raises(self):
        from app.pipeline import resume_brief
        with self.assertRaises(FileNotFoundError):
            resume_brief("doesnotexist")


class TestConfigStatus(unittest.TestCase):
    def test_both_fi_keys_required_names_only(self):
        import os
        from unittest.mock import patch
        from app.tracing import config_status, missing_required
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(missing_required(),
                             ["FI_API_KEY", "FI_SECRET_KEY"])
        with patch.dict(os.environ, {"FI_API_KEY": "x"}, clear=True):
            self.assertEqual(missing_required(), ["FI_SECRET_KEY"])
            status = config_status()
            self.assertTrue(status["FI_API_KEY"])
            self.assertFalse(status["FI_SECRET_KEY"])
            self.assertNotIn("x", str(status.values()))
