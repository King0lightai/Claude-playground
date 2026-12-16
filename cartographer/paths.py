"""Paths and edges — the first topology layer of the cartographer.

A single conversation traces a *path*: the ordered sequence of questions the
person moved through, turn after turn. The bag-of-questions view (see ``run.py``
before this module existed) counts *what* a corpus asks. The map lives one level
up, in *what follows what* — the transitions between questions. Lay many paths
on top of each other and the recurring transitions are the roads of the map.

This module turns conversations into paths, paths into directed edges, and
accumulates both into a :class:`PathGraph`. It is still deliberately naive: two
questions are "the same node" only if they normalize to the same string (see
``extract.normalize``). Real node-merging — folding paraphrases together — is the
next big step and lives in a future session. See JOURNAL.md.
"""

import collections

from .cluster import DEFAULT_THRESHOLD, cluster_questions, is_glue
from .corpus import conversation_texts
from .extract import extract_questions

# A directed transition from one normalized question to the next.
Edge = tuple[str, str]


def conversation_path(conversation: dict) -> list[str]:
    """Extract the ordered path of questions through a single conversation.

    Turns are read in order and their questions concatenated, so the path
    reflects the real sequence the person moved through — across turns, not just
    within one. Returns an empty list for a conversation with no questions.
    """
    path: list[str] = []
    for text in conversation_texts(conversation):
        path.extend(extract_questions(text))
    return path


def path_edges(path: list[str]) -> list[Edge]:
    """The directed edges of a path: each consecutive (from, to) pair.

    A path of one question has no edges. A question repeated back-to-back
    produces a self-edge ``(q, q)`` — an honest signal that the conversation
    circled on the same node, which the loop/resolve work will build on.
    """
    return list(zip(path, path[1:]))


class PathGraph:
    """An accumulating map of a corpus: nodes, directed edges, and paths.

    Not a fancy graph library — just the counts that matter for reading
    topology: how often each question shows up (``nodes``), how often each
    transition happens (``edges``), and the raw paths so later passes (loop vs.
    resolve, clustering) have the sequences to work from.
    """

    def __init__(self) -> None:
        self.nodes: "collections.Counter[str]" = collections.Counter()
        self.edges: "collections.Counter[Edge]" = collections.Counter()
        self.paths: list[list[str]] = []
        # Set when the graph was built with node-merging; None otherwise. Lets
        # callers ask which phrasings folded into a node (see cluster.Clustering).
        self.clustering = None
        # How many glue questions (pure moves, see cluster.is_glue) were left out
        # of the paths when built with drop_glue=True; 0 otherwise.
        self.glue_dropped = 0

    def add_path(self, path: list[str]) -> None:
        """Fold one path into the graph."""
        if not path:
            return
        self.paths.append(path)
        for node in path:
            self.nodes[node] += 1
        for edge in path_edges(path):
            self.edges[edge] += 1

    def add_conversation(self, conversation: dict) -> None:
        """Extract a conversation's path and fold it in."""
        self.add_path(conversation_path(conversation))

    @property
    def path_count(self) -> int:
        return len(self.paths)

    @property
    def node_count(self) -> int:
        """Number of distinct question-nodes seen."""
        return len(self.nodes)

    @property
    def edge_count(self) -> int:
        """Number of distinct transitions seen."""
        return len(self.edges)

    def successors(self, node: str) -> "collections.Counter[str]":
        """Where does this node lead? Counted next-questions, most common first.

        The seed of navigation: from a given question, what do people ask next?
        """
        out: "collections.Counter[str]" = collections.Counter()
        for (src, dst), weight in self.edges.items():
            if src == node:
                out[dst] += weight
        return out

    def most_common_transitions(self, n: int | None = None) -> list[tuple[Edge, int]]:
        """The most-travelled transitions, most frequent first."""
        return self.edges.most_common(n)


def build_graph(
    conversations: list[dict],
    *,
    cluster: bool = False,
    threshold: float = DEFAULT_THRESHOLD,
    drop_glue: bool = False,
) -> PathGraph:
    """Build a :class:`PathGraph` from a list of conversation dicts.

    With ``cluster=False`` (the default) two questions are the same node only if
    they normalize to the same string — the naive view. With ``cluster=True``,
    paraphrases are folded first (see :mod:`cartographer.cluster`): the corpus's
    questions are merged into nodes by content-word similarity, every path is
    relabelled to its nodes' representatives, and the resulting
    :class:`~cartographer.cluster.Clustering` is stored on ``graph.clustering``.
    Merging is what lets edges start to stack — the first time the map shows
    weather instead of a scatter of count-1 roads.

    With ``drop_glue=True``, questions with no topic at all ("why", "what of
    that", "do you not agree" — see :func:`cartographer.cluster.is_glue`) are
    left out of the content paths before anything else happens, and their
    number is kept on ``graph.glue_dropped``. They are moves, not places: kept
    in, two "why?"s land on one node and read as a loop when nothing was
    returned to. The path then steps straight over them, so an edge joins the
    two topical questions either side of the glue.
    """
    raw_paths = [conversation_path(conversation) for conversation in conversations]

    graph = PathGraph()
    if drop_glue:
        kept = [[q for q in path if not is_glue(q)] for path in raw_paths]
        graph.glue_dropped = sum(len(a) - len(b) for a, b in zip(raw_paths, kept))
        raw_paths = kept
    if cluster:
        counts = collections.Counter(q for path in raw_paths for q in path)
        clustering = cluster_questions(counts, threshold)
        graph.clustering = clustering
        raw_paths = [[clustering.label(q) for q in path] for path in raw_paths]

    for path in raw_paths:
        graph.add_path(path)
    return graph
