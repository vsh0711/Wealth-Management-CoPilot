# Fresh install from the README (29 November, 8 GB Mac)

README steps 1 to 3, in a new folder holding only the project files and the weights zip, with
empty package and model caches and no Hugging Face sign-in. Log: `log.txt`.

| Step | Result |
|---|---|
| Install packages | passed |
| Download 2 embedders and 3 base models (1.6 GB) | passed; file hashes identical to those used in this project |
| Unpack and check the weights | 6 checkpoints match their run logs |
| Smoke test, index, one question | passed; answered from KN-004 |
| Console | started and answered its first request |
| Smoke training, three roles | passed; peak 2.6, 1.3, 4.0 GiB; full-run estimates 8, 2 and 59 minutes |

Smoke estimates vary between runs: an earlier one on this Mac gave 11, 3 and 73 minutes.

Not covered: step 4 (the full case run), installing `uv` and Python itself (Python 3.12 was
already present), Linux and Windows, and a clone from a remote repository.
