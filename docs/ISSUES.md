# Next issues

### 1. Test the importer on real solver exports
Results by position are tested on Simufact Welding particle results. The time history
importers (`load_welding_csv` and `load_wide_csv`) have only been tested on hand-written
files and synthetic data. Try them on raw exports from Simufact, Abaqus or others, and
support their headers and layout.
**Done when** at least one raw time history export loads without a column override.
