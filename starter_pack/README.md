# AI Engineer – Three SLMs / Fifty-Case Benchmark

All materials are **synthetic, invented and for technical assessment only**. They are not live account data, regulatory guidance, market prices or investment recommendations.

## Candidate materials
- `corpus/`: 30 Markdown knowledge sources with explicit status, effective dates and access scope. Some are archived or adversarial by design.
- `data/`: structured operational fixtures + 120 **unlabelled** seed utterances. You must design your own training targets and datasets, expand data, document annotation choices, and prevent leakage.
- `evaluation/candidate_use_cases.csv`: 50 scenario descriptions. C01–C35 are implementation and demonstration cases. H36–H50 are public stress-test themes; precise assessment prompts are kept with interviewer. No model-to-case mapping is supplied.
- `contracts/`: minimal schemas. You may extend these but preserve interoperability.
- `templates/`: empty metric reporting matrices to populate using real experiments.

Use a local open-weight compact model when API quotas are insufficient. Three independently trained SLM artifacts are required; a hosted API alone does not count. Provide checkpoint/adaptor hashes and reproducible training commands.

The intended research problem is **choosing the purpose, training strategy, retrieval layout, and routing policy** based on evidence. There is no prescribed architecture or predetermined correct mapping.

## Evaluation integrity
Do not train on C01-C35 case wording or H36-H50 evaluation prompts. Isolate your validation/test examples by source family and paraphrase group. The unlabelled seed utterances are not a gold standard and should not be treated as labeled model targets. The evaluator will assess unseen paraphrases and adversarial conditions.


## Laptop-only execution (mandatory)
**Reference hardware:** 4-core CPU, 8 GB RAM, ~10 GB free disk. No GPU, CUDA, Docker, cloud compute, hosted vector database, API key or paid plan is required. Do not train full-scale LLMs from scratch.

- Choose lightweight pretrained models and train **three** genuinely different adapters/checkpoints sequentially. The candidate determines each model's purpose, architecture, learning objectives, data and runtime routing; no mapping is supplied.
- Keep peak process RAM <=6 GB; budget approximately 6 hours of aggregate CPU training on the reference laptop; log measured time rather than assuming it.
- For the requested 3/5/10-epoch comparison, checkpoint a **single** continuous 10-epoch run if feasible. For the other two models, two checkpoint comparisons suffice. Early stopping is permitted with explanation.
- Small minibatches, limited token lengths, local storage, SQLite FTS/BM25 and compact embedding indexes are valid. Three retrieval paths need not be three databases.
- CLI/terminal UI is valid; run 35 cases sequentially or using bounded concurrency. Use short generated documents for the 1,000-document indexing benchmark. No 1,000-call LLM test is expected.
- Provide four reproducible steps: install CPU dependencies, smoke-test one prompt, train/retrain three small models, evaluate C01-C35. Include peak RAM, disk consumption, training durations and CPU details.
- Local-only mode must work without hosted inference. Free API access is optional and cannot be needed to pass.

For a portable preflight check using Python standard library only, run `python check_laptop.py`.
