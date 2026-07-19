# deepPPT v0.1.3

This patch makes deck-wide layout QA follow the slide order declared by
PowerPoint instead of relying on internal `slideN.xml` file names.

- `qa_layout.py` now resolves slide order through `ppt/presentation.xml` and
  its relationship map before running sequence checks.
- Transitional and Strict OOXML document relationship namespaces are
  supported when resolving slide references.
- Layout QA fails explicitly when presentation order cannot be resolved rather
  than silently checking package-number order.
- Regression coverage includes reordered decks that previously caused false
  negatives or false positives in consecutive key-finding checks.
