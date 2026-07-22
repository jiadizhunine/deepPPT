# deepPPT v0.1.5

This patch makes presentation-order consumers validate only relationships that
the deck actually references.

- Slide relationship ids are collected from `presentation.xml` before their
  targets are resolved.
- Unused or orphaned slide relationships no longer block text extraction or
  layout QA.
- Referenced relationships still receive strict type, target mode, path, and
  package-member validation.
- Regression coverage distinguishes harmless orphan relationships from invalid
  relationships used by the declared slide order.
