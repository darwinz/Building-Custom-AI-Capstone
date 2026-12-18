"""CPU screen (not evidence): candidate p3 = p2 user-turn rules + a system message about citation format."""
import runpy, sys
SYSTEM = ("You answer questions using only the numbered passages the user provides. Every sentence of your answer "
          "ends with the ID of the passage that supports it, in square brackets, exactly as the IDs appear in the "
          "passages, for example: The handle is made of steel [doc_example]. If the passages do not contain the "
          "answer, you reply with the exact refusal sentence the user gives and nothing else.")
src = open(f"{sys.argv[2]}").read()
patch = '''
_orig_chat_inputs = chat_inputs
def chat_inputs(prompt):
    return gen_tokenizer.apply_chat_template(
        [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}], add_generation_prompt=True,
        tokenize=True, return_dict=True, return_tensors="pt").to(gen_model.device)
PROMPT_RULES["p3"] = list(PROMPT_RULES["p2"])
RAG_PROMPT_VERSION = "p3"
'''
src = src.replace('run(gen, "generator (1.5B, CPU)")', 'run(gen, "generator (1.5B, CPU)")\nns["SYSTEM"] = ' + repr(SYSTEM) + '\nrun(' + repr(patch) + ', "p3 patch")')
src = src.replace('run(cell("# D2.4 · rag_answer"), "rag_answer")', 'run(cell("# D2.4 · rag_answer"), "rag_answer")')
exec(compile(src, "screen_p3", "exec"), {"__name__": "__main__"})
