# Known gaps

Good places to start contributing. None of these has been started.

- **Simufact time histories.** Path plots are supported. Exports of temperature against
  time from Simufact have not been seen, so the importer may need changes for them.
- **Drilling power.** Checked by hand only. A published example with a stated specific
  cutting force would confirm it.
- **Line buffers.** `production.expected_output` assumes enough buffer between stations.
  A simulation could show how much output a line with small buffers loses.
