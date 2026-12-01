"""Optional integration checks; use local tokenizers and tiny random CPU weights only."""

import importlib.util
from contextlib import ExitStack
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from benchmarks.mathcraft.common import ROOT, models
from benchmarks.mathcraft.suite import generation_items, messages


@unittest.skipUnless(
    importlib.util.find_spec("transformers") and importlib.util.find_spec("torch"),
    "Inference dependencies not installed",
)
class AdapterTests(unittest.TestCase):
    def test_backend_initialization_checks_residency_without_dispatch_metadata(self):
        """Exercise the constructor that failed on Narval, with simulated CUDA devices."""
        import torch
        from transformers import Qwen3_5ForConditionalGeneration
        from benchmarks.mathcraft.inference import Backend

        cases = [
            (1, ["cuda:0"], None, None),
            (2, ["cuda:0", "cuda:1"], None, None),
            (1, ["cuda:0"], {"": 0}, None),
            (1, ["cpu"], None, "Parameters are not distributed"),
            (1, ["meta"], None, "Parameters are not distributed"),
            (2, ["cuda:0"], None, "Parameters are not distributed"),
            (1, ["cuda:0", "cpu"], None, "Parameters are not distributed"),
            (1, ["cuda:1"], None, "Parameters are not distributed"),
            (1, [], None, "Parameters are not distributed"),
            (1, ["cuda:0"], {"": "cpu"}, "offload forbidden"),
            (1, ["cuda:0"], {"": "disk"}, "offload forbidden"),
        ]
        for count, devices, mapping, error in cases:
            with self.subTest(count=count, devices=devices, mapping=mapping):
                params = [
                    SimpleNamespace(
                        device=torch.device(device),
                        dtype=torch.bfloat16,
                        numel=lambda: 64,
                    )
                    for device in devices
                ]
                loaded = SimpleNamespace(
                    eval=Mock(),
                    parameters=lambda: iter(params),
                    generation_config=SimpleNamespace(to_dict=lambda: {}),
                )
                if mapping is not None:
                    loaded.hf_device_map = mapping
                with ExitStack() as stack:
                    for name, value in {
                        "device_count": count,
                        "is_available": True,
                        "get_device_properties": SimpleNamespace(
                            name="NVIDIA A100-SXM4-40GB",
                            total_memory=40 * 1024**3,
                        ),
                        "get_device_capability": (8, 0),
                        "manual_seed_all": None,
                        "synchronize": None,
                    }.items():
                        stack.enter_context(
                            patch.object(torch.cuda, name, return_value=value)
                        )
                    stack.enter_context(
                        patch.object(
                            Qwen3_5ForConditionalGeneration,
                            "from_pretrained",
                            return_value=loaded,
                        )
                    )
                    stack.enter_context(
                        patch("benchmarks.mathcraft.inference.Tokenizer")
                    )
                    stack.enter_context(
                        patch(
                            "benchmarks.mathcraft.inference.read_json",
                            return_value={"weights_present": True},
                        )
                    )
                    spec = dict(models()["qwen-9b"], gpus=count)
                    if error:
                        with self.assertRaisesRegex(RuntimeError, error):
                            Backend(spec, "/unused-test-cache")
                    else:
                        backend = Backend(spec, "/unused-test-cache")
                        self.assertEqual(
                            backend.details["device_map"],
                            None
                            if mapping is None
                            else {k: str(v) for k, v in mapping.items()},
                        )
                        self.assertEqual(
                            backend.details["parameter_devices"],
                            {device: 64 for device in devices},
                        )

    def test_tiny_qwen35_and_mistral_bf16_text_generation(self):
        import torch
        from transformers import (
            AutoConfig,
            Qwen3_5ForConditionalGeneration,
            Mistral3ForConditionalGeneration,
        )

        cache = ROOT / "cache/tokenizers"
        if any(
            not (cache / k / "config.json").exists() for k in ("qwen-9b", "mistral-24b")
        ):
            self.skipTest("Pinned configurations not staged locally")
        for key, klass in [
            ("qwen-9b", Qwen3_5ForConditionalGeneration),
            ("mistral-24b", Mistral3ForConditionalGeneration),
        ]:
            config = AutoConfig.from_pretrained(cache / key, local_files_only=True)
            text = config.text_config
            for name, value in dict(
                vocab_size=128,
                hidden_size=32,
                intermediate_size=64,
                num_hidden_layers=2,
                num_attention_heads=4,
                num_key_value_heads=2,
                head_dim=8,
                max_position_embeddings=128,
                eos_token_id=2,
                pad_token_id=0,
            ).items():
                setattr(text, name, value)
            if key.startswith("qwen"):
                for name, value in dict(
                    linear_num_key_heads=2,
                    linear_num_value_heads=4,
                    linear_key_head_dim=8,
                    linear_value_head_dim=8,
                    layer_types=["linear_attention", "full_attention"],
                ).items():
                    setattr(text, name, value)
                text.rope_parameters.update(
                    mrope_section=[1, 1, 2], partial_rotary_factor=1.0
                )
                vision = dict(
                    depth=1,
                    hidden_size=32,
                    intermediate_size=64,
                    num_heads=4,
                    out_hidden_size=32,
                    num_position_embeddings=16,
                    patch_size=2,
                    temporal_patch_size=2,
                )
            else:
                vision = dict(
                    num_hidden_layers=1,
                    hidden_size=32,
                    intermediate_size=64,
                    num_attention_heads=4,
                    head_dim=8,
                    image_size=16,
                    patch_size=2,
                )
            for name, value in vision.items():
                setattr(config.vision_config, name, value)
            model = klass(config).to(dtype=torch.bfloat16).eval()
            with torch.inference_mode():
                output = model.generate(
                    torch.tensor([[1, 4, 7]]),
                    max_new_tokens=2,
                    do_sample=False,
                    pad_token_id=0,
                    eos_token_id=2,
                )
            self.assertEqual(output.shape[0], 1)
            self.assertGreater(output.shape[1], 3)

    def test_tiny_cpu_model_exercises_real_generate_api(self):
        import torch
        from transformers import Qwen2Config, Qwen2ForCausalLM
        from benchmarks.mathcraft.inference import Backend

        class TinyTokenizer:
            def encode(self, chat):
                return [1, 4, 7]

            def decode(self, tokens):
                return str(tokens)

        backend = object.__new__(Backend)
        backend.torch = torch
        backend.count = 0
        backend.sync = lambda: None
        backend.tokenizer = TinyTokenizer()
        backend.model = Qwen2ForCausalLM(
            Qwen2Config(
                vocab_size=16,
                hidden_size=16,
                intermediate_size=32,
                num_hidden_layers=1,
                num_attention_heads=2,
                num_key_value_heads=1,
                eos_token_id=2,
                bos_token_id=1,
                pad_token_id=0,
            )
        ).eval()
        result = backend.generate([{"role": "user", "content": "test"}], 2, 30)
        self.assertEqual(result["input_tokens"], 3)
        self.assertGreater(result["output_tokens"], 0)
        self.assertLessEqual(result["output_tokens"], 2)
        self.assertIn(result["finish_reason"], ("eos", "length"))

    def test_all_official_templates_return_ids_and_disable_qwen_thinking(self):
        from benchmarks.mathcraft.inference import Tokenizer

        cache = ROOT / "cache/tokenizers"
        if any(not (cache / key / "mathcraft-stage.json").exists() for key in models()):
            self.skipTest("Pinned tokenizers not staged locally")
        for key, spec in models().items():
            tokenizer = Tokenizer(cache / key, spec)
            tokens = tokenizer.encode(messages(generation_items()[0]))
            self.assertGreater(len(tokens), 50)
            self.assertTrue(all(type(t) is int for t in tokens))
            if spec["loader"] == "qwen35":
                suffix = tokenizer.tokenizer.decode(tokens[-12:])
                self.assertIn("</think>", suffix)


if __name__ == "__main__":
    unittest.main()
