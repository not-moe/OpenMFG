"""Command line interface. Run ``openmfg --help`` for the list of commands."""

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
    weld.add_argument("file", help="CSV, or Abaqus X-Y report (.rpt)")
    weld.add_argument("--sep", default=",", help="column separator (default: comma)")
    weld.add_argument("--decimal", default=".", help="decimal mark (default: point)")
    weld.add_argument("--wide", action="store_true", help="file has one column per location")
    weld.add_argument("--displacement", help="matching displacement file, with --wide")
    weld.add_argument("--out", help="folder for a report with plots")

    profile = commands.add_parser("profile", help="summarise results by position, without time")
    profile.add_argument("file", help="CSV, or Excel workbook with one run per sheet")
    profile.add_argument("--displacement", help="matching displacement file")
    profile.add_argument("--sep", default=",", help="column separator (default: comma)")
    profile.add_argument("--decimal", default=".", help="decimal mark (default: point)")

    compare = commands.add_parser("compare", help="compare a simulation with thermocouple data")
    compare.add_argument("measured")
    compare.add_argument("simulated")
    compare.add_argument("--wide", action="store_true", help="files have one column per location")
    for command in (weld, compare):
        command.add_argument(
            "--unit", choices=("c", "k", "f"), default="c", help="temperature unit of .rpt files"
        )
    compare.add_argument("--no-align", action="store_true", help="do not match the peak times")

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

    turn = commands.add_parser("turn", help="estimate a turning pass")
    turn.add_argument("--diameter", type=float, required=True, help="workpiece diameter, mm")
    turn.add_argument("--vc", type=float, required=True, help="cutting speed, m/min")
    turn.add_argument("--feed", type=float, required=True, help="feed, mm/rev")
    turn.add_argument("--ap", type=float, required=True, help="depth of cut, mm")
    turn.add_argument("--length", type=float, required=True, help="feed length, mm")

    drill = commands.add_parser("drill", help="estimate drilling into solid material")
    drill.add_argument("--diameter", type=float, required=True, help="drill diameter, mm")
    drill.add_argument("--vc", type=float, required=True, help="cutting speed, m/min")
    drill.add_argument("--feed", type=float, required=True, help="feed, mm/rev")
    drill.add_argument("--depth", type=float, required=True, help="feed distance per hole, mm")
    drill.add_argument("--holes", type=int, default=1)

    for command in (mill, turn, drill):
        command.add_argument("--kc", type=float, help="specific cutting force, N/mm²")
        command.add_argument("--max-rpm", type=float, help="spindle speed limit")
    return parser


def _run(args: argparse.Namespace) -> None:
    if args.command == "weld":
        if args.file.lower().endswith(".rpt"):
            data = welding.load_abaqus_report(args.file, temperature_unit=args.unit)
        elif args.wide:
            data = welding.load_wide_csv(
                args.file, args.displacement, sep=args.sep, decimal=args.decimal
            )
        elif args.displacement:
            raise ValueError("--displacement needs --wide")
        else:
            data = welding.load_welding_csv(args.file, sep=args.sep, decimal=args.decimal)
        print(welding.summarize(data).T.to_string(float_format="{:.2f}".format))
        if args.out:
            from .visualization import write_welding_report

            print(f"\nReport: {write_welding_report(data, args.out)}")
    elif args.command == "profile":
        table = welding.summarize_profiles(
            welding.load_profiles(args.file, args.displacement, sep=args.sep, decimal=args.decimal)
        )
        print(table.T.to_string(float_format="{:.2f}".format))
        if "temperature_spikes" in table and table["temperature_spikes"].any():
            print("\nCheck the temperature spikes: they may be real or copying mistakes.")
    elif args.command == "compare":

        def load(path):
            if path.lower().endswith(".rpt"):
                return welding.load_abaqus_report(path, temperature_unit=args.unit)
            return welding.load_wide_csv(path) if args.wide else welding.load_welding_csv(path)

        table = welding.compare_locations(
            load(args.measured), load(args.simulated), align=not args.no_align
        )
        print(table.T.to_string(float_format="{:.2f}".format))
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
        _print_cut(_estimate_cut(args))


def _estimate_cut(args: argparse.Namespace) -> cnc.CuttingResult:
    common = dict(
        diameter_mm=args.diameter,
        cutting_speed_m_min=args.vc,
        specific_cutting_force_n_mm2=args.kc,
        max_spindle_rpm=args.max_rpm,
    )
    if args.command == "turn":
        return cnc.turning(
            feed_mm_rev=args.feed, depth_of_cut_mm=args.ap, length_mm=args.length, **common
        )
    if args.command == "drill":
        return cnc.drilling(feed_mm_rev=args.feed, depth_mm=args.depth, holes=args.holes, **common)
    return cnc.milling(
        teeth=args.teeth,
        feed_per_tooth_mm=args.fz,
        axial_depth_mm=args.ap,
        radial_depth_mm=args.ae,
        path_length_mm=args.length,
        **common,
    )


def _print_cut(result: cnc.CuttingResult) -> None:
    print(f"Spindle speed:  {result.spindle_rpm:.0f} rev/min")
    print(f"Feed rate:      {result.feed_mm_min:.0f} mm/min")
    print(f"Removal rate:   {result.mrr_cm3_min:.1f} cm³/min")
    print(f"Cutting time:   {result.cutting_time_min:.2f} min")
    if result.power_kw is not None:
        print(f"Cutting power:  {result.power_kw:.2f} kW")
        print(f"Cutting torque: {result.torque_nm:.2f} N·m")


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _run(args)
    except (ImportError, OSError, ValueError) as error:
        print(f"openmfg: error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
