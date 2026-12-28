# Next issues

Work that has not been started. Each entry can be opened as a GitHub issue.

### 1. Test the importer on real solver exports
The importer has only been tested on small hand-written files and synthetic data.
Collect exports that can be shared (Simufact, Abaqus or others), add small samples
as fixtures, and support their headers and layout.
**Done when** at least one real export loads without a column override.

### 2. Import wide-format files
Some exports have one column per node (`Time, Node 1, Node 2`) instead of a
location column. Reshape these into the standard table.
**Done when** wide and long versions of the same data give identical summaries.

### 3. Compare simulation with thermocouple data
Align two histories in time, interpolate to common points, and report peak error
and RMS error.
**Done when** a known offset between two curves is recovered in a test.

### 4. Model station downtime and scrap in line analysis
`analyze_line` gives an upper limit. Add availability and yield per station and
report the expected good output.
**Done when** results match a worked example from a cited textbook.

### 5. Add drilling and turning time and power
Follow the structure of `cnc.milling`.
**Done when** each function is checked against a published example.
