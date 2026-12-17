"""Glue — questions that are pure moves, with no content to return to."""

import unittest

from cartographer.cluster import is_glue
from cartographer.corpus import load_jsonl
from cartographer.loops import shape_graph
from cartographer.paths import build_graph


def convo(cid, *turns):
    return {"id": cid, "turns": list(turns)}


class TestIsGlue(unittest.TestCase):
    def test_stock_dialogue_prompts_are_glue(self):
        for q in ("why", "what of that", "who is he", "said", "do you not agree",
                  "what do you mean", "why do you think so",
                  "what do you say to this answer", "where does he say so"):
            with self.subTest(q=q):
                self.assertTrue(is_glue(q))

    def test_one_topical_word_is_enough_to_be_a_place(self):
        # The threshold is "nothing topical", not "fewer than two words": a
        # short real question is still somewhere you can come back to.
        for q in ("what is recursion", "when does it stop", "what is a monad, really",
                  "what actually works here", "you will tell me about virtue"):
            with self.subTest(q=q):
                self.assertFalse(is_glue(q))

    def test_vocatives_at_the_edges_are_not_topics(self):
        for q in ("how do you mean, socrates", "what is it, nicias", "socrates, why"):
            with self.subTest(q=q):
                self.assertTrue(is_glue(q))
        # ...but the topic next to the name still counts.
        self.assertFalse(is_glue("socrates, what is colour"))

    def test_assent_checks_are_glue(self):
        for q in ("is not that true", "am i not right", "do you now understand what i mean",
                  "is it not so"):
            with self.subTest(q=q):
                self.assertTrue(is_glue(q))

    def test_known_blind_spot_mid_sentence_vocative(self):
        # A name in the middle survives as a content word. Pinned so a fix is noticed.
        self.assertFalse(is_glue("tell me, socrates, why"))


class TestDropGlue(unittest.TestCase):
    def test_glue_is_removed_from_paths_and_nodes(self):
        graph = build_graph(
            [convo("a", "What is recursion? Why? What do you mean? Why does it recurse?")],
            drop_glue=True,
        )
        self.assertEqual(graph.paths, [["what is recursion", "why does it recurse"]])
        self.assertNotIn("why", graph.nodes)
        self.assertEqual(graph.glue_dropped, 2)

    def test_default_keeps_glue(self):
        graph = build_graph([convo("a", "What is recursion? Why?")])
        self.assertEqual(graph.paths, [["what is recursion", "why"]])
        self.assertEqual(graph.glue_dropped, 0)

    def test_repeated_glue_is_not_a_loop(self):
        convos = [convo("a", "What is virtue? Why? Is courage virtue? Why?")]
        kept = shape_graph(build_graph(convos, cluster=True))
        dropped = shape_graph(build_graph(convos, cluster=True, drop_glue=True))
        self.assertTrue(kept.shapes[0].looped)       # "why" ... "why" reads as a return
        self.assertFalse(dropped.shapes[0].looped)   # but nothing was returned to

    def test_all_glue_conversation_leaves_no_path(self):
        graph = build_graph([convo("a", "Why? What of that?")], drop_glue=True)
        self.assertEqual(graph.paths, [])
        self.assertEqual(graph.glue_dropped, 2)


class TestSocraticGlue(unittest.TestCase):
    """The finding that motivated glue (session 015), pinned on the real corpus."""

    @classmethod
    def setUpClass(cls):
        convos = load_jsonl("examples/socratic_dialogues.jsonl")
        cls.kept = shape_graph(build_graph(convos, cluster=True))
        cls.dropped = shape_graph(build_graph(convos, cluster=True, drop_glue=True))

    def revisited(self, report):
        return {node for shape in report.shapes for node in shape.revisited_nodes}

    def test_glue_was_a_large_share_of_the_loops(self):
        before = sum(len(s.revisits) for s in self.kept.shapes)
        after = sum(len(s.revisits) for s in self.dropped.shapes)
        self.assertEqual(before, 31)
        self.assertLessEqual(after, 22)

    def test_stock_prompts_stop_reading_as_returns(self):
        for node in ("why", "what of that", "do you not agree", "said"):
            with self.subTest(node=node):
                self.assertIn(node, self.revisited(self.kept))
                self.assertNotIn(node, self.revisited(self.dropped))

    def test_the_real_aporiai_survive(self):
        # Meno keeps coming back to whether virtue is taught; Euthyphro to what
        # piety is. These are the returns the dialogues are famous for.
        survivors = self.revisited(self.dropped)
        self.assertIn("is virtue taught or not", survivors)
        self.assertIn("what is piety, and what is impiety", survivors)


class TestFiveDialogues(unittest.TestCase):
    def test_lysis_keeps_returning_to_its_question(self):
        convos = load_jsonl("examples/plato_five.jsonl")
        report = shape_graph(build_graph(convos, cluster=True, drop_glue=True))
        lysis = report.shapes[[c["id"] for c in convos].index("lysis")]
        returns = [node for _, node in lysis.revisits]
        self.assertGreaterEqual(returns.count("can he who is not loved be a friend"), 3)


if __name__ == "__main__":
    unittest.main()
