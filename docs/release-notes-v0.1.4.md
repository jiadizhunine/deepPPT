# deepPPT v0.1.4

This patch makes slide-order consumers handle valid root-absolute OOXML
relationship targets consistently with the package checker.

- Text extraction and layout QA now reuse the shared OPC target resolver.
- Slide relationships such as `/ppt/slides/slide1.xml` resolve to the correct
  package member instead of being prefixed a second time.
- Resolved slide targets are required to remain under `ppt/slides/`.
- Regression coverage now exercises package checks, ordered text extraction,
  and layout QA with root-absolute slide targets.
