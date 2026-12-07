"""Download only tokenizer and quantized ONNX weights; no remote Python code."""
import os
from pathlib import Path
from huggingface_hub import snapshot_download
root=Path(os.getenv('ATLAS_MODEL_DIR', Path(__file__).resolve().parents[1]/'runtime/models/e5'))
snapshot_download('Xenova/multilingual-e5-small',revision=os.getenv('E5_REVISION','761b726dd34fb83930e26aab4e9ac3899aa1fa78'),allow_patterns=['onnx/model_quantized.onnx','tokenizer.json','tokenizer_config.json','config.json','special_tokens_map.json'],local_dir=root)
print('Local E5 model ready')
