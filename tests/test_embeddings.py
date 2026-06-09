from ccr_agent.embeddings import HashingEmbedder


def test_hashing_embedder_is_deterministic_and_normalized():
    embedder = HashingEmbedder(dimension=32)
    a = embedder.embed_one("restaurant food safety")
    b = embedder.embed_one("restaurant food safety")
    assert a == b
    assert len(a) == 32
    norm = sum(value * value for value in a) ** 0.5
    assert 0.99 <= norm <= 1.01

