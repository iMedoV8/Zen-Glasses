import numpy as np

from zen_glasses.models.embedder import Embedder, TorchEmbedder
from zen_glasses.models.embedding import EmbeddingModel


def test_torch_embedder_handles_rgb_crops_and_empty_input():
    model = EmbeddingModel(name="stand_in", pretrained=False, image_size=64, embed_dim=16)
    embedder = TorchEmbedder(model, name="stand_in", dim=16, image_size=64, device="cpu")
    assert isinstance(embedder, Embedder)
    assert embedder.name == "stand_in"
    assert embedder.dim == 16

    rng = np.random.default_rng(42)
    crops = [rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8) for h, w in [(30, 40), (64, 64), (48, 32)]]
    embeddings = embedder.embed(crops)
    assert embeddings.shape == (3, 16)
    assert embeddings.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(embeddings, axis=1), 1, atol=1e-6)
    np.testing.assert_allclose(embedder.embed(crops[:1])[0], embeddings[0], atol=1e-6)

    empty = embedder.embed([])
    assert empty.shape == (0, 16)
    assert empty.dtype == np.float32
