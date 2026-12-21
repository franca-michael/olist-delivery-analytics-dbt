# CI sample

500 orders of the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
and the related rows of the other tables, so every key points to a row in the sample.
Edge cases of the OTIF rule (every non-delivered status and delivered orders without a
delivery date) are always included.

- Built by `scripts/make_ci_sample.py` (seed 42), from the full CSVs in `data/raw/`.
- Used by the GitHub Actions workflow, and for a quick local run without downloading from Kaggle.
- Source data by Olist, licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).