# OpenMFG

Open-source Python tools for manufacturing process analysis, production
optimization, simulation data processing, and engineering visualization.

| Module | What it does |
|---|---|
| `openmfg.welding` | Imports welding simulation CSVs, converts units, validates data, and finds peak and final temperature and displacement, t8/5 and heat input |
| `openmfg.production` | Takt time, throughput, bottleneck, line balance and OEE |
| `openmfg.cnc` | Speeds, feeds, removal rate, cutting time, power, chip thinning and turning roughness |
| `openmfg.visualization` | Temperature, displacement and line balance plots, and Markdown reports |

This is an early version. The welding importer has not yet been tested on real
solver exports.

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

## Limits

- Machining results are first-pass estimates. Check them against tool supplier data
  and machine limits before cutting.
- Line throughput ignores downtime, scrap, buffers and variability.
- t8/5 is only as good as the time step and the simulation behind it.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [list of next issues](docs/ISSUES.md).

## License

[MIT](LICENSE)
