# Submission workspace

`consolidated/` is the human-review copy of the final code, canonical CSV outputs, maps, executed notebook, requirements and reproduction notes.

Run `scripts/build_verification_package.py` with the exact CSV submitted to Kaggle and the required team metadata to create `submission_packages/<TeamName>_Code.zip`. The builder checks final artifacts, preserves the supplied prediction file byte-for-byte, records its SHA-256 hash, excludes raw/supplied data and historical duplicate outputs, and rejects a ZIP larger than 50 MB.

See [PIPELINE.md](PIPELINE.md) for the end-to-end environment setup, external inputs, run order, validation, staging, and ZIP-building commands. See [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for rerun limitations. Do not use a regenerated prediction file: pass the exact CSV that was submitted to Kaggle.
