"""Command line interface: ``openmfg weld``, ``openmfg line`` and ``openmfg mill``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from . import __version__, cnc, production, welding


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="openmfg", description="Manufacturing engineering tools")
    parser.add_argument("--version", action="version", version=f"openmfg {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    weld = commands.add_parser("weld", help="summarise a welding simulation CSV")
    weld.add_argument("csv")
    weld.add_argument("--sep", default=",", help="column separator (default: comma)")
    weld.add_argument("--decimal", default=".", help="decimal mark (default: point)")
    weld.add_argument("--out", help="folder for a report with plots")

    line = commands.add_parser("line", help="analyse station cycle times")
    line.add_argument("csv", help="CSV with station and cycle_time_s columns")
    line.add_argument("--takt", type=float, help="takt time in seconds")
    line.add_argument("--out", help="folder for a report with a plot")

    mill = commands.add_parser("mill", help="estimate milling parameters")
    mill.add_argument("--diameter", type=float, required=True, help="cutter diameter, mm")
    mill.add_argument("--teeth", type=int, required=True)
    mill.add_argument("--vc", type=float, required=True, help="cutting speed, m/min")
    mill.add_argument("--fz", type=float, required=True, help="feed per tooth, mm")
    mill.add_argument("--ap", type=float, required=True, help="axial depth, mm")
    mill.add_argument("--ae", type=float, required=True, help="radial depth, mm")
    mill.add_argument("--length", type=float, required=True, help="feed path length, mm")
    mill.add_argument("--kc", type=float, help="specific cutting force, N/mm²")
    mill.add_argument("--max-rpm", type=float, help="spindle speed limit")
    return parser


def _run(args: argparse.Namespace) -> None:
    if args.command == "weld":
        data = welding.load_welding_csv(args.csv, sep=args.sep, decimal=args.decimal)
        print(welding.summarize(data).T.to_string(float_format="{:.2f}".format))
        if args.out:
            from .visualization import write_welding_report

            print(f"\nReport: {write_welding_report(data, args.out)}")
    elif args.command == "line":
        table = production.summarize_cycle_times(production.load_cycle_times(args.csv))
        means = table["mean"].to_dict()
        result = production.analyze_line(means, args.takt)
        print(table.to_string(float_format="{:.2f}".format))
        print(f"\nBottleneck:          {result.bottleneck} ({result.cycle_time_s:.1f} s)")
        print(f"Maximum throughput:  {result.throughput_per_hour:.1f} units/h")
        print(f"Balance efficiency:  {result.balance_efficiency:.1%}")
        if args.takt is not None:
            print(f"Meets takt:          {'yes' if result.meets_takt else 'no'}")
        if args.out:
            from .visualization import write_line_report

            print(f"\nReport: {write_line_report(means, args.out, args.takt)[0]}")
    else:
        result = cnc.milling(
            diameter_mm=args.diameter,
            teeth=args.teeth,
            cutting_speed_m_min=args.vc,
            feed_per_tooth_mm=args.fz,
            axial_depth_mm=args.ap,
            radial_depth_mm=args.ae,
            path_length_mm=args.length,
            specific_cutting_force_n_mm2=args.kc,
            max_spindle_rpm=args.max_rpm,
        )
        print(f"Spindle speed:  {result.spindle_rpm:.0f} rev/min")
        print(f"Table feed:     {result.feed_mm_min:.0f} mm/min")
        print(f"Removal rate:   {result.mrr_cm3_min:.1f} cm³/min")
        print(f"Cutting time:   {result.cutting_time_min:.2f} min")
        if result.power_kw is not None:
            print(f"Cutting power:  {result.power_kw:.2f} kW")
            print(f"Cutting torque: {result.torque_nm:.2f} N·m")


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _run(args)
    except (OSError, ValueError) as error:
        print(f"openmfg: error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
