"""Generate the sample CSV files in examples/data.

The data is SYNTHETIC. Temperatures follow Rosenthal's thick-plate solution for a
moving point heat source, with constant carbon steel properties. Displacements are
an illustrative curve with no mechanical model behind them. Cycle times are random
draws around made-up station means. None of it is measured or exported from
simulation software.
"""

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).parent / "data"

AMBIENT_C = 25.0
POWER_W = 0.8 * 25 * 200  # efficiency * volts * amps
SPEED_M_S = 0.005
CONDUCTIVITY = 41.0  # W/(m K)
DIFFUSIVITY = 9.1e-6  # m²/s
SOURCE_START_M = -0.05  # the arc passes the tracking points at t = 10 s


def rosenthal(time_s, offset_m):
    xi = SOURCE_START_M + SPEED_M_S * time_s  # arc position relative to the point
    distance = np.hypot(xi, offset_m)
    # The point lies at -xi in the frame moving with the arc.
    rise = POWER_W / (2 * np.pi * CONDUCTIVITY * distance)
    return AMBIENT_C + rise * np.exp(-SPEED_M_S * (distance - xi) / (2 * DIFFUSIVITY))


def main():
    DATA.mkdir(exist_ok=True)
    time = np.arange(0, 120.01, 0.25)
    frames = []
    for offset_mm, final_mm in ((6, 0.62), (9, 0.48), (14, 0.30)):
        shape = 1 / (1 + np.exp(-(time - 14) / 4)) * (1 - 0.15 * np.exp(-((time - 22) ** 2) / 60))
        frames.append(
            pd.DataFrame(
                {
                    "Location": f"{offset_mm} mm from weld",
                    "Time [s]": time,
                    "Temperature [°C]": rosenthal(time, offset_mm / 1000).round(2),
                    "Displacement [mm]": (final_mm * (shape - shape[0])).round(4),
                }
            )
        )
    pd.concat(frames).to_csv(DATA / "welding_synthetic.csv", index=False, encoding="utf-8")

    rng = np.random.default_rng(42)
    stations = {"Load": 32, "Tack": 41, "Weld": 58, "Inspect": 37, "Unload": 24}
    rows = [
        {"station": name, "cycle_time_s": round(rng.normal(mean, 0.04 * mean), 1)}
        for name, mean in stations.items()
        for _ in range(10)
    ]
    pd.DataFrame(rows).to_csv(DATA / "cycle_times_synthetic.csv", index=False)


if __name__ == "__main__":
    main()
