import json
import unittest
from unittest.mock import patch
from benchmarks.mathcraft_v3.backend import Tokenizer as BrokenTokenizer
from benchmarks.mathcraft_delivery.backend import Tokenizer, TransformersBackend
from benchmarks.mathcraft_delivery.formatting import layout, format_question
from benchmarks.mathcraft_v2.scoring import math_spans


class DecoderTests(unittest.TestCase):
    def mistral(self, klass):
        from mistral_common.tokens.tokenizers.base import SpecialTokenPolicy
        from mistral_common.tokens.tokenizers.mistral import MistralTokenizer
        class Instruct:
            def decode(self, tokens, special_token_policy=SpecialTokenPolicy.IGNORE):
                return '{}'+('</s>' if special_token_policy==SpecialTokenPolicy.KEEP and 2 in tokens else '')
        underlying = object.__new__(MistralTokenizer)
        underlying.instruct_tokenizer = Instruct()
        tokenizer = object.__new__(klass)
        tokenizer.model = {'loader':'mistral3'}
        tokenizer.tokenizer = underlying
        return tokenizer

    def test_reproduces_real_mistral_wrapper_api_failure(self):
        with self.assertRaisesRegex(TypeError, 'skip_special_tokens'):
            self.mistral(BrokenTokenizer).split([1,2],[2])

    def test_mistral_dispatch_uses_real_wrapper_special_token_policy(self):
        result = self.mistral(Tokenizer).split([1,2],[2])
        self.assertEqual(result['response'],'{}')
        self.assertEqual(result['response_raw'],'{}</s>')
        self.assertEqual(result['final_output_tokens'],1)
        self.assertEqual(result['final_response_status'],'ok')

    def test_qwen_keeps_hugging_face_behavior_and_leak_detection(self):
        class HF:
            def decode(self,tokens,skip_special_tokens=False):
                return '{}'+('' if skip_special_tokens else '<think>leak')
        tokenizer=object.__new__(Tokenizer)
        tokenizer.model={'loader':'qwen35'};tokenizer.tokenizer=HF()
        self.assertEqual(tokenizer.split([1,2],[2])['final_response_status'],'thinking_leak')

    def test_backend_explicitly_selects_corrected_tokenizer(self):
        def parent(backend,*args):backend.details={}
        with patch('benchmarks.mathcraft_v3.backend.TransformersBackend.__init__',parent),patch('benchmarks.mathcraft_delivery.backend.Tokenizer') as token:
            backend=TransformersBackend('mistral-24b','/fixture/cache',{})
            self.assertIs(backend.tokenizer,token.return_value)
            self.assertEqual(backend.details['decoder_adapter'],'mathcraft_delivery-v1')


class LayoutTests(unittest.TestCase):
    def test_display_delimiters_get_app_owned_newlines(self):
        source='A step: $$x+1=3$$ and then $$x=2$$.'
        result,changes=layout(source)
        self.assertIn('\n\n$$\nx+1=3\n$$\n\n',result)
        self.assertTrue(changes['changed'])
        a,_=math_spans(source);b,_=math_spans(result)
        self.assertEqual([s['latex'] for s in a],[s['latex'].strip() for s in b])

    def test_fraction_placement_is_deterministic(self):
        result,changes=layout(r'Use $\frac{3}{4}$ cup.')
        self.assertEqual(changes['fraction_promotions'],1)
        self.assertIn('$$\n'+r'\frac{3}{4}'+'\n$$',result)
        self.assertTrue(result.endswith('\n\ncup.'))

    def test_layout_is_idempotent(self):
        for source in ('A $$x=2$$ next $$y=3$$.', '$$x=2$$$$y=3$$', r'Use $\frac{3}{4}$ cup.'):
            once, _ = layout(source)
            self.assertEqual(layout(once)[0], once)

    def test_flat_inline_math_is_unchanged(self):
        source='Use $x=3$ in the equation.'
        self.assertEqual(layout(source)[0],source)

    def test_ambiguous_input_is_rejected_instead_of_repaired(self):
        for source in ('Unclosed $x', 'Mixed $$x$',r'A price \$5.', '`$x$`'):
            with self.subTest(source=source), self.assertRaises(ValueError):layout(source)

    def test_math_values_and_metadata_are_never_repaired(self):
        question={k:'Use $$2+2=5$$.' for k in ('prompt','solution','answer','hint','teacherTip')}
        question.update(format='Short Answer',verification_expression=None)
        result,_=format_question(question)
        self.assertIn('2+2=5',result['answer'])
        self.assertEqual(result['format'],question['format'])
        self.assertEqual(question['answer'],'Use $$2+2=5$$.')
        self.assertIn('\\n',json.dumps(result))


if __name__=='__main__':unittest.main()
