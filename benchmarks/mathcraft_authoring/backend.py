"""Token capture precedes all text decoding, unlike the historical v3 backend."""
import time
from benchmarks.mathcraft.inference import Backend as Loader
from .protocol import MODELS, profile
from pathlib import Path

class Backend(Loader):
    def __init__(self,key,cache,limits):
        from benchmarks.mathcraft_delivery.backend import Tokenizer
        super().__init__(MODELS[key],cache)
        self.tokenizer=Tokenizer(Path(cache)/key,MODELS[key])
        self.profile=profile(key);self.limits=limits
        self.details.update(engine='transformers',effective_profile=self.profile,decoder_adapter='delivery-family-dispatch',token_capture='before_decode')

    def generate(self,messages,seed,capture):
        import transformers
        from benchmarks.mathcraft_v2.runner import PresencePenalty
        t=self.torch;p=self.limits;ids=self.tokenizer.encode(messages)
        if len(ids)>p['max_input_tokens']:raise ValueError('Input ceiling exceeded; input is never truncated')
        t.manual_seed(seed);t.cuda.manual_seed_all(seed)
        device=self.model.get_input_embeddings().weight.device
        inp=t.tensor([ids],dtype=t.long,device=device)
        eos=self.model.generation_config.eos_token_id
        if eos is None:raise ValueError('Missing EOS token')
        eos_ids=eos if isinstance(eos,list) else [eos]
        cfg=transformers.GenerationConfig(**{k:v for k,v in self.profile.items() if k not in ('enable_thinking','presence_penalty')},num_beams=1,max_new_tokens=p['max_new_tokens'],max_time=p['timeout_seconds'],use_cache=True,eos_token_id=eos,pad_token_id=self.model.generation_config.pad_token_id or eos_ids[0])
        processors=[PresencePenalty(len(ids),self.profile['presence_penalty'])] if self.profile['presence_penalty'] else []
        self.sync();start=time.perf_counter()
        with t.inference_mode():
            output=self.model.generate(input_ids=inp,attention_mask=t.ones_like(inp),generation_config=cfg,logits_processor=transformers.LogitsProcessorList(processors))
        self.sync();seconds=time.perf_counter()-start;tokens=output[0,len(ids):].tolist()
        finish='eos' if tokens and tokens[-1] in eos_ids else 'length' if len(tokens)>=p['max_new_tokens'] else 'timeout' if seconds>=p['timeout_seconds'] else 'other'
        raw=dict(generated_token_ids=tokens,input_tokens=len(ids),output_tokens=len(tokens),generation_seconds=seconds,finish_reason=finish,tokens_per_second=len(tokens)/seconds if seconds else None)
        return decode_result(self.tokenizer,raw,eos_ids,capture)


def decode_result(tokenizer,raw,eos_ids,capture):
    capture(raw)  # Durable evidence even if split raises.
    return {**raw,**tokenizer.split(raw["generated_token_ids"],eos_ids)}
