# External datasets

This directory is reserved for third-party datasets used in offline research and
evaluation. Raw archives, extracted data, and generated translations are ignored
by Git. Do not use these files as the production medicine catalogue and do not
redistribute them without checking their original terms.

## UCI Drug Review Dataset (Drugs.com)

- Source page: https://archive.ics.uci.edu/dataset/462/drug+review+dataset+drugs+com
- Original archive: https://archive.ics.uci.edu/ml/machine-learning-databases/00462/drugsCom_raw.zip
- Local raw path: `uci_drugs_com/raw/`

Patient reviews are anecdotal reports, not verified treatment recommendations or
prescribing evidence. The raw ZIP is not retained after extraction because the
two TSV source files are sufficient for the repeatable cleaning pipeline.
