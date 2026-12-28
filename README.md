# OpenMFG

Open-source Python tools for manufacturing process analysis, production
optimization, simulation data processing, and engineering visualization.

| Module | What it does |
|---|---|
| `openmfg.welding` | Imports welding simulation CSVs, converts units, validates data, and finds peak and final temperature and displacement, t8/5 and heat input. Compares simulations with thermocouple data |
| `openmfg.production` | Takt time, throughput, bottleneck, line balance, output with downtime and scrap, and OEE |
| `openmfg.cnc` | Milling, turning and drilling: speeds, feeds, removal rate, cutting time, power, chip thinning and turning roughness |
| `openmfg.visualization` | Temperature, displacement and line balance plots, and Markdown reports |

This is an early version. The reader for results by position has been tested on Simufact
Welding particle results from eight simulations. The time history importers have not yet
been tested on raw solver exports.

## Install

Requires Python 3.10 or newer. From a copy of this repository:

```
python -m pip install -e ".[dev]"
```

## Command line

```
openmfg weld examples/data/welding_synthetic.csv --out output/weld
openmfg line examples/data/cycle_times_synthetic.csv --takt 55 --out output/line
openmfg mill --diameter 10 --teeth 3 --vc 300 --fz 0.05 --ap 5 --ae 4 --length 500 --kc 800
openmfg turn --diameter 50 --vc 120 --feed 0.2 --ap 3 --length 100 --kc 3100
openmfg drill --diameter 15 --vc 50 --feed 0.15 --depth 30 --holes 5
openmfg compare measured.csv simulated.csv
openmfg profile results.xlsx
```

![Temperature history at three distances from a weld, from synthetic data](docs/temperature.png)

*Synthetic data from Rosenthal's moving heat source solution. See
[generate_sample_data.py](examples/generate_sample_data.py).*

## Python

```python
from openmfg import cnc, production, welding
from openmfg.visualization import plot_temperature

data = welding.load_welding_csv("examples/data/welding_synthetic.csv")
print(welding.summarize(data))
plot_temperature(data).savefig("temperature.png")

line = production.analyze_line({"Load": 32, "Weld": 58, "Inspect": 37}, takt_s=55)
print(line.bottleneck, line.throughput_per_hour, line.meets_takt)

print(cnc.spindle_speed(cutting_speed_m_min=300, diameter_mm=10))
```

### Welding CSV format

One row per location and time step:

```
Location,Time [s],Temperature [°C],Displacement [mm]
Node 12,0.0,25.0,0.0
Node 12,0.5,310.2,0.04
```

Location and displacement are optional. Units in the header are converted to s, °C
and mm. If your headers are not recognised, name them:

```python
welding.load_welding_csv("export.csv", {"temperature_c": "TEMP_N42 [K]"})
```

Files with one column per location (`Time [s],Node 1 [K],Node 2 [K]`) load with
`welding.load_wide_csv("temperature.csv", "displacement.csv")` or
`openmfg weld temperature.csv --wide`. The displacement file is optional.

### Results by position

`openmfg profile` reads tables without a time column, such as particle results from
Simufact Welding:

```
Particle #,Particle Temperature (degC),Particle Displacement (mm)
1,100.0,0.50
2,150.0,0.42
```

An Excel workbook can hold one simulation per sheet, so a study of voltage or travel speed
is summarised in one table. Single points that stand apart from their neighbours are listed
for checking. Excel files need `python -m pip install -e ".[excel]"`.

### Comparing with thermocouple data

`openmfg compare` shifts the simulation so that the peaks coincide, then reports peak,
RMS and largest error for each location. Location names must match in both files. Use
`--no-align` when both records share a clock.

## Limits

- Machining results are first-pass estimates. Check them against tool supplier data
  and machine limits before cutting.
- `analyze_line` ignores downtime and scrap. `expected_output` includes them, but assumes
  enough buffer that stations do not starve or block each other.
- t8/5 is only as good as the time step and the simulation behind it.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [list of next issues](docs/ISSUES.md).

## License

[MIT](LICENSE)
