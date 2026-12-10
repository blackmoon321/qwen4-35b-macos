# Third-party notice

This repository contains one piece of text written by someone else.

## OpenAI Codex CLI base prompt

- **Where it is here:** the `model_messages.instructions_template` field of [strata/codex/models.json](strata/codex/models.json).
- **What it is:** the unmodified content of `codex-rs/models-manager/prompt.md` from <https://github.com/openai/codex> at tag `rust-v0.174.0` (SHA-256 of the text: `ac8ae107a0d72fe3476b430afb161ea4e67da2e446d778aefc44828160559807`).
- **Why it is here:** Codex's model catalog format requires a prompt for every model entry; this is the prompt Codex itself uses for a model it has no entry for.
- **Copyright and license:** Copyright 2025 OpenAI. Licensed under the Apache License, Version 2.0; a copy is in [licenses/Apache-2.0.txt](licenses/Apache-2.0.txt).

Nothing else in this repository is copied from that project. The models, the LoRA, the MTP draft layer, llama.cpp and Strata are not part of this repository: the install scripts download them from their own sources, listed in [docs/artifacts.md](docs/artifacts.md), and each stays under its own license.
