"""Embeddings texte <-> image avec SigLIP 2 (multilingue)."""
import cv2
import numpy as np
import torch
from transformers import AutoModel, AutoProcessor

from .config import EMBED_BATCH, EMBED_DIM, SIGLIP_MODEL


def _pooled(out):
    """transformers 5 renvoie un BaseModelOutputWithPooling pour image/text."""
    return out.pooler_output if hasattr(out, "pooler_output") else out


def _l2_normalize(feats: torch.Tensor) -> torch.Tensor:
    return feats / feats.norm(dim=-1, keepdim=True).clamp_min(1e-12)


class Embedder:
    """Encode images et textes dans le même espace (vecteurs normalisés L2)."""

    def __init__(self, device: str = "cuda", model_name: str = SIGLIP_MODEL,
                 half: bool = True):
        self.device = torch.device(device)
        self.model_name = model_name
        self.dim = EMBED_DIM
        self.processor = AutoProcessor.from_pretrained(model_name)
        dtype = torch.float16 if (half and self.device.type == "cuda") else torch.float32
        self.model = AutoModel.from_pretrained(model_name).eval().to(
            device=self.device, dtype=dtype)

    def _to_device(self, inp) -> dict:
        inp = inp.to(self.device)
        for k, v in list(inp.items()):
            if torch.is_tensor(v) and v.is_floating_point():
                inp[k] = v.to(self.model.dtype)
        return inp

    @torch.inference_mode()
    def embed_images(self, images_bgr: list[np.ndarray]) -> np.ndarray:
        if not images_bgr:
            return np.zeros((0, EMBED_DIM), dtype=np.float32)
        chunks: list[np.ndarray] = []
        for start in range(0, len(images_bgr), EMBED_BATCH):
            batch = images_bgr[start:start + EMBED_BATCH]
            rgb = [cv2.cvtColor(im, cv2.COLOR_BGR2RGB) for im in batch]
            inp = self._to_device(self.processor(images=rgb, return_tensors="pt"))
            feats = _pooled(self.model.get_image_features(**inp)).float()
            feats = _l2_normalize(feats)
            chunks.append(feats.cpu().numpy().astype(np.float32))
        return np.concatenate(chunks, axis=0)

    @torch.inference_mode()
    def embed_text(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, EMBED_DIM), dtype=np.float32)
        inp = self._to_device(self.processor(
            text=list(texts), padding="max_length", truncation=True,
            return_tensors="pt"))
        feats = _pooled(self.model.get_text_features(**inp)).float()
        feats = _l2_normalize(feats)
        return feats.cpu().numpy().astype(np.float32)
