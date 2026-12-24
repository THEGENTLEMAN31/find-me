"""Embeddings texte <-> image avec SigLIP 2 (multilingue)."""
import cv2
import numpy as np
import torch
from transformers import AutoModel, AutoProcessor

from .config import SIGLIP_MODEL


def _pooled(out):
    return out.pooler_output if hasattr(out, "pooler_output") else out


class Embedder:
    """Encode images et textes dans le même espace (vecteurs normalisés L2)."""

    def __init__(self, device: str = "cuda"):
        self.device = torch.device(device)
        self.processor = AutoProcessor.from_pretrained(SIGLIP_MODEL)
        self.model = AutoModel.from_pretrained(SIGLIP_MODEL).eval().to(self.device)

    @torch.no_grad()
    def embed_images(self, images_bgr: list[np.ndarray]) -> np.ndarray:
        if not images_bgr:
            return np.zeros((0, 768), dtype=np.float32)
        rgb = [cv2.cvtColor(im, cv2.COLOR_BGR2RGB) for im in images_bgr]
        inp = self.processor(images=rgb, return_tensors="pt").to(self.device)
        feats = _pooled(self.model.get_image_features(**inp)).float()
        feats = feats / feats.norm(dim=-1, keepdim=True)
        return feats.cpu().numpy().astype(np.float32)

    @torch.no_grad()
    def embed_text(self, texts: list[str]) -> np.ndarray:
        inp = self.processor(text=list(texts), padding="max_length", truncation=True,
                             return_tensors="pt").to(self.device)
        feats = _pooled(self.model.get_text_features(**inp)).float()
        feats = feats / feats.norm(dim=-1, keepdim=True)
        return feats.cpu().numpy().astype(np.float32)
