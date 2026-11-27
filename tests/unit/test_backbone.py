import socket

import torch

from zen_glasses.models.embedding import EmbeddingModel, load_backbone


def test_stand_in_builds_and_embeds_without_a_network_call(monkeypatch):
    def reject_connection(*args, **kwargs):
        raise AssertionError("The stand-in should run without a network connection.")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    settings = {"name": "vit_tiny_patch16_224", "pretrained": False, "image_size": 64}
    backbone = load_backbone(**settings)
    assert hasattr(backbone, "blocks")
    assert hasattr(backbone, "norm")

    model = EmbeddingModel(embed_dim=16, **settings).eval()
    with torch.inference_mode():
        embeddings = model(torch.zeros(2, 3, 64, 64))

    assert embeddings.shape == (2, 16)
    torch.testing.assert_close(embeddings.norm(dim=1), torch.ones(2))
