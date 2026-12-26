"""Use the published LVIS embeddings from the Ultralytics checkpoint."""

import numpy as np
from ultralytics import YOLOE
from ultralytics.utils import ROOT, YAML

model = YOLOE(".build/yoloe-26s-seg-pf.pt").model.eval()
groups = list(YAML.load(ROOT / "cfg/datasets/lvis.yaml")["names"].values())
names = [group.split("/")[0] for group in groups]
assert model.pe.shape == (1, len(names), 512)
np.savez("models/vocab.npz", names=names, groups=groups, vectors=model.pe.cpu().numpy())
