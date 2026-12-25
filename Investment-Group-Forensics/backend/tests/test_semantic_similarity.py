import math
import unittest

from semantic_similarity import (
    cosine_similarity,
    find_semantically_similar_messages,
)


class FakeEncoder:
    def __init__(self, vectors_by_text):
        self.vectors_by_text = vectors_by_text
        self.encoded_texts = None
        self.options = None

    def encode(self, sentences, **kwargs):
        self.encoded_texts = sentences
        self.options = kwargs
        return [self.vectors_by_text[text] for text in sentences]


class SemanticSimilarityTests(unittest.TestCase):
    def test_finds_paraphrase_and_returns_cosine_score_and_pair_metadata(self):
        paraphrase = "Your investment will become twice its value within one week."
        unrelated = "Please verify the regulator registration before investing."
        encoder = FakeEncoder(
            {
                "Double your money in 7 days.": [1.0, 0.0],
                paraphrase: [0.8, 0.6],
                unrelated: [0.0, 1.0],
            }
        )
        messages = [
            {"sender": "A", "message": "Double your money in 7 days."},
            {"sender": "B", "message": paraphrase},
            {"sender": "C", "message": unrelated},
        ]

        matches = find_semantically_similar_messages(
            messages,
            threshold=0.75,
            encoder=encoder,
        )

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["match_type"], "semantic")
        self.assertEqual(matches[0]["similarity"], 0.8)
        self.assertEqual((matches[0]["index_1"], matches[0]["index_2"]), (0, 1))
        self.assertEqual(matches[0]["sender_1"], "A")
        self.assertEqual(matches[0]["sender_2"], "B")
        self.assertEqual(encoder.encoded_texts, [message["message"] for message in messages])
        self.assertTrue(encoder.options["normalize_embeddings"])
        self.assertFalse(encoder.options["show_progress_bar"])

    def test_skips_short_messages_and_does_not_load_model_without_a_pair(self):
        messages = [
            {"message": ""},
            {"message": "one two three"},
        ]
        encoder = FakeEncoder({})

        matches = find_semantically_similar_messages(
            messages,
            min_words=4,
            encoder=encoder,
        )

        self.assertEqual(matches, [])
        self.assertIsNone(encoder.encoded_texts)

    def test_cosine_similarity_handles_zero_vectors_and_dimension_errors(self):
        self.assertEqual(cosine_similarity([0.0, 0.0], [1.0, 2.0]), 0.0)
        self.assertAlmostEqual(
            cosine_similarity([1.0, 0.0], [1.0, 1.0]),
            1 / math.sqrt(2),
        )
        with self.assertRaises(ValueError):
            cosine_similarity([1.0], [1.0, 2.0])

    def test_validates_threshold_and_required_message_fields(self):
        for invalid_threshold in (-0.1, 1.1, True, "high"):
            with self.subTest(threshold=invalid_threshold):
                with self.assertRaises(ValueError):
                    find_semantically_similar_messages(
                        [],
                        threshold=invalid_threshold,
                        encoder=FakeEncoder({}),
                    )

        with self.assertRaises(ValueError):
            find_semantically_similar_messages([{"sender": "A"}])


if __name__ == "__main__":
    unittest.main()
