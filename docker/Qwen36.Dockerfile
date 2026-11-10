# Reuse the already available official ARM64 CUDA 13 / PyTorch 2.13 base.
# The Qwen3.6 model and vLLM release are selected explicitly below.
FROM vllm/vllm-openai:qwen38-flash-next@sha256:fc120ece0a388cc0aa1caad4a9f1cd92113484ab7ec2fd0efadd62585be05bf8
COPY vllm-0.28.0-cp38-abi3-manylinux_2_28_aarch64.whl /tmp/vllm-0.28.0-cp38-abi3-manylinux_2_28_aarch64.whl
RUN python3 -m pip install --no-cache-dir --no-deps /tmp/vllm-0.28.0-cp38-abi3-manylinux_2_28_aarch64.whl \
 && rm /tmp/vllm-0.28.0-cp38-abi3-manylinux_2_28_aarch64.whl \
 && python3 -c "import torch, importlib.metadata as m; assert torch.__version__.startswith('2.13.0'); assert m.version('vllm') == '0.28.0'; assert m.version('flashinfer-python') == m.version('flashinfer-cubin') == '0.6.17'; from vllm.model_executor.models.qwen3_5 import Qwen3_5MoeForConditionalGeneration"
# Keep the base's matched FlashInfer 0.6.17 Python/cubin/JIT bundle.
# This differs from the wheel's 0.6.16.post3 Python pin and requires real API tests.
ENTRYPOINT ["python3", "-m", "vllm.entrypoints.openai.api_server"]
