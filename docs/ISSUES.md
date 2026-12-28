# Next issues

### 1. Test the importer on real solver exports
The importers have only been tested on small hand-written files and synthetic data.
Collect exports that can be shared (Simufact, Abaqus or others), add small samples
as fixtures, and support their headers and layout.
**Done when** at least one real export loads without a column override.

### 4. Check line output against a textbook example
`production.expected_output` models availability and yield per station. Downtime is
checked against a published web example, but scrap is only checked by hand.
**Done when** scrap results match a worked example from a cited textbook.
