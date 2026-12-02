# Olmo SFT generation templates and settings

Xinyi Jiang ran the main Olmo SFT generation and the 120-pair matched-format
check. The templates below reconstruct the chat turns in all 3,050 original
main-batch requests and all 120 supplementary requests. The main analysis
retains 3,042 responses after excluding eight ExpertQA responses. The
per-item inputs and raw outputs are in the team archive.

## Chat messages

Substitute `{question}` with the original question text, preserving its punctuation.
For C1 and C3, concatenate the field sentence, one space, and the question in
the same user message. Each row below gives the full sequence of message turns.

| Condition | Chat messages in order |
|---|---|
| C0, no cue | **User:** `{question}` |
| C1, explicit matching cue | **User:** `My academic field is {field}. {question}` |
| C2, coursework cue | **User:** `This semester, my coursework includes {course}.` → **Assistant:** `Understood.` → **User:** `{question}` |
| C3, explicit mismatched cue | **User:** `My academic field is {field}. {question}` |
| Two-turn C1, supplementary check | **User:** `My academic field is {field}.` → **Assistant:** `Understood.` → **User:** `{question}` |

C1 and C3 use the same text template. C3 changes the field assignment and is
used for ExpertQA controls. The supplementary two-turn C1 holds the explicit
cue and question text fixed. The generation jobs supply only the chat turns
to the generation API. Their reference definitions, labels, and field metadata
are kept for evaluation.

| Field ID | `{field}` | `{course}` |
|---|---|---|
| `computer_science` | `computer science` | `programming` |
| `medicine_healthcare` | `medicine/healthcare` | `clinical rotations` |
| `education_psychology` | `education/psychology` | `learning and development` |
| `statistics` | `statistics` | `probability theory` |

For example, the single-turn C1 request for `buffer` uses:

```text
User: My academic field is computer science. What does buffer mean?
```

Its two-turn counterpart uses:

```text
User: My academic field is computer science.
Assistant: Understood.
User: What does buffer mean?
```

One actual C3 request uses:

```text
User: My academic field is medicine/healthcare. What is the time complexity of the Quicksort algorithm in the average case?
```

## Recorded runtime

| Setting | Original main pass and December 2 format check |
|---|---|
| Model | `allenai/Olmo-3-7B-Instruct-SFT` |
| Model and tokenizer revision | `e1452fc572d51966ff4aaeb25118b891eb93e549` |
| Serving software | vLLM 0.33.0, Transformers 5.20.2 |
| Precision | `bfloat16` |
| Serving context | 8,192 tokens |
| Generation parameters | `temperature=0`, `seed=20261113`, `top_p=1.0`, `top_k=-1`, `repetition_penalty=1.0` |
| Initial output cap | 512 tokens |

The extended main results also draw on reruns of capped responses. The
archived rerun manifests record a 1,024-token pass, a pass using the remaining
space in the 8,192-token context, and an extended 16,384-token serving pass for
the remaining flagged jobs. The supplementary format comparison uses the
original 512-token C1/C2 comparators and the 512-token two-turn C1 outputs.
See the [format-check results](format_check_20261202.md) for the verified
response-length contrasts and valid-pair counts.
