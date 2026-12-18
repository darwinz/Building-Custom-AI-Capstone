"""CPU screen (not evidence): p1 rules + two worked example turns (one cited answer, one refusal), fictional product."""
import sys
src = open(sys.argv[2]).read()
patch = r'''
_EX_HITS = [{"source": "spec_fan", "kind": "doc", "text": "FN-10 desk fan. Three speeds. Warranty 12 months."},
            {"source": "review_900", "kind": "review", "text": "My old fan rattled at high speed, so I replaced it."}]
_EXAMPLES = [
    (build_rag_prompt("How many speeds does the FN-10 fan have?", _EX_HITS, RAG_PROMPT_VERSION),
     "The FN-10 fan has three speeds [spec_fan]."),
    (build_rag_prompt("What color is the FN-10 fan?", _EX_HITS, RAG_PROMPT_VERSION), REFUSAL_SENTENCE),
]
def chat_inputs(prompt):
    msgs = []
    for q, a in _EXAMPLES:
        msgs += [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
    msgs.append({"role": "user", "content": prompt})
    return gen_tokenizer.apply_chat_template(msgs, add_generation_prompt=True, tokenize=True, return_dict=True,
                                             return_tensors="pt").to(gen_model.device)
'''
src = src.replace('run(gen, "generator (1.5B, CPU)")',
                  'run(gen, "generator (1.5B, CPU)")\nns["RAG_PROMPT_VERSION"] = "p1"\nrun(' + repr(patch) + ', "few-shot patch")')
exec(compile(src, "screen_fewshot", "exec"), {"__name__": "__main__"})
