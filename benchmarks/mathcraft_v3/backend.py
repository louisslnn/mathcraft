from __future__ import annotations
import json
import time
import urllib.request
from urllib.parse import urlparse
from pathlib import Path
from benchmarks.mathcraft.inference import Backend as Loader, Tokenizer as BaseTokenizer
from benchmarks.mathcraft_v2.runner import PresencePenalty
from .protocol import MODELS, STAGES, profile, schema


class Tokenizer(BaseTokenizer):
    def encode(self,chat):
        if self.model['loader']!='qwen35':return super().encode(chat)
        return self.tokenizer.apply_chat_template(chat,tokenize=True,add_generation_prompt=True,
                return_dict=False,enable_thinking=False)

    def split(self,tokens,eos):
        content=tokens[:-1] if tokens and tokens[-1] in eos else tokens
        raw=self.tokenizer.decode(tokens,skip_special_tokens=False)
        # No end-of-thinking token is required in non-thinking mode. Never turn a
        # leaked reasoning block into a final candidate by substring extraction.
        text=self.tokenizer.decode(content,skip_special_tokens=True)
        leaked='<think>' in raw or '</think>' in raw
        return {'response_raw':raw,'response':text,'reasoning_tokens':None,
                'final_output_tokens':len(content),'final_response_status':'thinking_leak' if leaked or '<think>' in text else 'ok'}


class TransformersBackend(Loader):
    def __init__(self,key,cache,limits):
        super().__init__(MODELS[key],cache)
        self.tokenizer=Tokenizer(Path(cache)/key,MODELS[key]);self.profile=profile(key);self.limits=limits
        self.details.update(engine='transformers',effective_profile=self.profile,qwen_thinking=False)

    def generate(self,messages,seed,item):
        import transformers
        t=self.torch;p=self.limits;ids=self.tokenizer.encode(messages)
        if len(ids)>p['max_input_tokens']:raise ValueError('Input ceiling exceeded; never truncate')
        t.manual_seed(seed);t.cuda.manual_seed_all(seed)
        device=self.model.get_input_embeddings().weight.device
        inp=t.tensor([ids],dtype=t.long,device=device)
        eos=self.model.generation_config.eos_token_id
        if eos is None:raise ValueError('Missing model EOS token')
        eos_ids=eos if isinstance(eos,list) else [eos]
        cfg=transformers.GenerationConfig(**{k:v for k,v in self.profile.items() if k not in ('enable_thinking','presence_penalty')},
            num_beams=1,max_new_tokens=p['max_new_tokens'],max_time=p['timeout_seconds'],use_cache=True,
            eos_token_id=eos,pad_token_id=self.model.generation_config.pad_token_id or eos_ids[0])
        processors=[PresencePenalty(len(ids),self.profile['presence_penalty'])] if self.profile['presence_penalty'] else []
        self.sync()
        for i in range(self.count):t.cuda.reset_peak_memory_stats(i)
        start=time.perf_counter()
        with t.inference_mode():
            output=self.model.generate(input_ids=inp,attention_mask=t.ones_like(inp),generation_config=cfg,
                                      logits_processor=transformers.LogitsProcessorList(processors))
        self.sync();seconds=time.perf_counter()-start;generated=output[0,len(ids):].tolist()
        finish='eos' if generated and generated[-1] in eos_ids else 'length' if len(generated)>=p['max_new_tokens'] else 'timeout' if seconds>=p['timeout_seconds'] else 'other'
        return {**self.tokenizer.split(generated,eos_ids),'finish_reason':finish,'input_tokens':len(ids),
                'output_tokens':len(generated),'generated_token_ids':generated,'generation_seconds':seconds,
                'gpu_seconds':seconds*self.count,'tokens_per_second':len(generated)/seconds if seconds else None,
                'peak_allocated_bytes':[t.cuda.max_memory_allocated(i) for i in range(self.count)],
                'peak_reserved_bytes':[t.cuda.max_memory_reserved(i) for i in range(self.count)]}


class ServerBackend:
    """Local Slurm vLLM server only. Unknown capabilities fail closed."""
    def __init__(self,key,url,proof,stage,limits,cache=None):
        parsed=urlparse(url)
        if parsed.scheme!='http' or parsed.hostname not in ('localhost','127.0.0.1','::1') or parsed.username or parsed.password:
            raise ValueError('Serving experiments require a local, unauthenticated Slurm server')
        self.key=key;self.url=url.rstrip('/');self.stage=stage;self.limits=limits;self.proof=proof
        self.tokenizer=Tokenizer(Path(cache)/key,MODELS[key]) if cache is not None else None
        required={'engine','engine_version','model_repo','model_revision','dtype','gpu_count','max_model_len',
                  'enable_thinking','prefix_caching_enabled','speculative_decoding_enabled','sampling_fields_verified','structured_outputs_verified','input_ceiling_enforced','startup_command','software','warmup_complete'}
        if not required <= set(proof):raise ValueError('Incomplete serving compatibility proof')
        if (proof['engine']!='vllm' or proof['model_repo']!=MODELS[key]['repo'] or
            proof['model_revision']!=MODELS[key]['revision'] or proof['dtype']!='bfloat16' or
            proof['gpu_count']!=MODELS[key]['gpus'] or proof['enable_thinking'] is not False or
            proof['max_model_len']<limits['max_input_tokens']+limits['max_new_tokens'] or
            proof['prefix_caching_enabled'] is not False or proof['speculative_decoding_enabled'] is not False or
            proof['sampling_fields_verified'] is not True or proof['input_ceiling_enforced']!=limits['max_input_tokens'] or
            proof['warmup_complete'] is not True or
            STAGES[stage]['constrained'] and proof['structured_outputs_verified'] is not True):
            raise ValueError('Serving configuration has not passed the required compatibility checks')
        available=self._request('/models')['data']
        if key not in [x['id'] for x in available]:raise ValueError('Server must expose the exact --served-model-name')
        self.details={'engine':'vllm','compatibility_proof':proof,'effective_profile':profile(key)}
        self.load_seconds=None

    def _request(self,path,payload=None):
        data=json.dumps(payload).encode() if payload is not None else None
        target=self.url.rsplit('/v1',1)[0]+path if path=='/version' else self.url+path
        req=urllib.request.Request(target,data=data,headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=self.limits['timeout_seconds']) as response:return json.load(response)

    def generate(self,messages,seed,item):
        p=profile(self.key)
        expected_input=len(self.tokenizer.encode(messages)) if self.tokenizer is not None else None
        if expected_input is not None and expected_input>self.limits['max_input_tokens']:
            raise ValueError('Input ceiling exceeded before server admission')
        payload={'model':self.key,'messages':messages,'seed':seed,'stream':False,'n':1,
                 'max_tokens':self.limits['max_new_tokens'],'temperature':p['temperature'],'top_p':p['top_p'],
                 'top_k':p['top_k'],'min_p':p['min_p'],'presence_penalty':p['presence_penalty'],
                 'repetition_penalty':p['repetition_penalty'],'chat_template_kwargs':{'enable_thinking':False}}
        if STAGES[self.stage]['constrained']:payload['structured_outputs']={'json':schema(item)}
        start=time.perf_counter();raw=self._request('/chat/completions',payload);seconds=time.perf_counter()-start
        choice=raw['choices'][0];msg=choice['message'];text=msg.get('content') or '';usage=raw['usage']
        if usage['prompt_tokens']>self.limits['max_input_tokens']:raise ValueError('Server violated input ceiling')
        if expected_input is not None and usage['prompt_tokens']!=expected_input:
            raise ValueError('Server tokenizer/template differs from the pinned local tokenizer')
        finish={'stop':'eos','length':'length'}.get(choice['finish_reason'],choice['finish_reason'])
        if seconds>self.limits['timeout_seconds']:finish='timeout'
        reasoning=msg.get('reasoning_content') or msg.get('reasoning')
        return {'response_raw':text,'response':text,'server_response':raw,'reasoning_tokens':None,
                'final_output_tokens':None,'final_response_status':'ok' if not reasoning and '<think>' not in text and '</think>' not in text else 'thinking_leak',
                'finish_reason':finish,'input_tokens':usage['prompt_tokens'],'output_tokens':usage['completion_tokens'],
                'generation_seconds':seconds,'gpu_seconds':None,
                'gpu_seconds_note':'HTTP duration includes queueing; concurrent GPU demand cannot be attributed per request',
                'tokens_per_second':usage['completion_tokens']/seconds if seconds else None}
