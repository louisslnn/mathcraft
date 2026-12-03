"""Corrected tokenizer dispatch for subsequent experiments, outside frozen v3."""
from pathlib import Path
from benchmarks.mathcraft_v3.backend import Tokenizer as V3Tokenizer
from benchmarks.mathcraft_v3.backend import TransformersBackend as V3Backend
from benchmarks.mathcraft_v3.protocol import MODELS


class Tokenizer(V3Tokenizer):
    def split(self, tokens, eos):
        if self.model['loader'] != 'mistral3':
            return super().split(tokens, eos)
        from mistral_common.tokens.tokenizers.base import SpecialTokenPolicy
        content = tokens[:-1] if tokens and tokens[-1] in eos else tokens
        raw = self.tokenizer.decode(tokens, special_token_policy=SpecialTokenPolicy.KEEP)
        text = self.tokenizer.decode(content, special_token_policy=SpecialTokenPolicy.IGNORE)
        leaked = '<think>' in raw or '</think>' in raw
        return {'response_raw': raw, 'response': text, 'reasoning_tokens': 0,
                'final_output_tokens': len(content),
                'final_response_status': 'thinking_leak' if leaked else 'ok'}


class TransformersBackend(V3Backend):
    """Same generation profile with a corrected family-specific decoder.

    This is not patched into historical runners. A new experiment must select
    this backend explicitly and record its own source identity and output path.
    """
    def __init__(self, key, cache, limits):
        super().__init__(key, cache, limits)
        self.tokenizer = Tokenizer(Path(cache) / key, MODELS[key])
        self.details.update(decoder_adapter='mathcraft_delivery-v1')
