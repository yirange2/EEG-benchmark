#!/usr/bin/env python3
"""Run the passive, single-target SSVEP block experiment."""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
sys.path.append(str(BASE_DIR.parent / "02-SSVEP"))
sys.path.append(str(BASE_DIR.parent))

import ssvep_task as original
from galea_pilot_markers import GaleaUdpMarkers, LslMarkers


CENTER_DEG = (0, 0)
STIMULUS_DIAMETER_DEG = 6.0
STIMULUS_DURATION_S = 5.0
INITIAL_FIXATION_DURATION_S = 1.0
ITI_DURATION_S = 1.0
REFRESH_SAMPLE_DURATION_S = 0.5


@dataclass(frozen=True)
class Condition:
    name: str
    frequency_hz: float
    trigger_code: int

    @property
    def trial_type(self) -> str:
        return f"ssvep_{self.frequency_hz:g}hz" if self.frequency_hz else "static"


CONDITIONS = tuple(Condition(*values) for values in original.TARGET_CONDITIONS)


def block_order_for_group(group: int) -> tuple[Condition, ...]:
    # Each condition occupies each position and precedes each other condition once.
    return tuple(CONDITIONS[(index + group - 1) % 4] for index in (0, 1, 3, 2))


def describe_design(group: int, repetitions: int, refresh_hz: float | None = None) -> dict:
    reference_refresh_hz = refresh_hz if refresh_hz is not None else original.EXPECTED_REFRESH_HZ
    return {
        "block_order_group": group,
        "blocks": [
            {
                "block_number": number,
                "condition": condition.name,
                "frequency_hz": condition.frequency_hz,
                "trigger_code": condition.trigger_code,
                "trials": repetitions,
            }
            for number, condition in enumerate(block_order_for_group(group), start=1)
        ],
        "planned_trials": len(CONDITIONS) * repetitions,
        "stimulation_s": STIMULUS_DURATION_S,
        "stimulation_frames": original.frames_for_seconds(STIMULUS_DURATION_S, reference_refresh_hz),
        "initial_fixation_s": INITIAL_FIXATION_DURATION_S,
        "initial_fixation_frames": original.frames_for_seconds(INITIAL_FIXATION_DURATION_S, reference_refresh_hz),
        "inter_trial_fixation_s": ITI_DURATION_S,
        "inter_trial_fixation_frames": original.frames_for_seconds(ITI_DURATION_S, reference_refresh_hz),
        "expected_refresh_hz": reference_refresh_hz,
        "refresh_rate_measured": refresh_hz is not None,
        "stimulus_position_deg": CENTER_DEG,
        "stimulus_diameter_deg": STIMULUS_DIAMETER_DEG,
    }


EVENT_COLUMNS = {
    "onset": {"Description": "Stimulation onset relative to the first stimulation flip", "Units": "s"},
    "duration": {"Description": "Measured time from the stimulation onset to the first fixation-only flip", "Units": "s"},
    "trial_type": {"Description": "Condition of the central circle", "Levels": {
        condition.trial_type: condition.name for condition in CONDITIONS
    }},
    "value": {"Description": "Condition code assigned to the stimulation-onset marker"},
    "trial_number": {"Description": "One-based trial index in the run"},
    "block_number": {"Description": "One-based block index in presentation order"},
    "trial_in_block": {"Description": "One-based trial index within the block"},
    "target_frequency_hz": {"Description": "Central stimulus frequency, with 0 denoting static", "Units": "Hz"},
    "target_location": {"Description": "Location of the stimulus", "Levels": {"center": "Screen center"}},
    "stimulus_frames": {"Description": "Number of stimulation frames drawn"},
    "stimulus_intervals_over_threshold": {"Description": "Stimulation frame intervals exceeding 1.5 expected frames"},
    "presentation_onset_s": {"Description": "PsychoPy timestamp of the first stimulation flip", "Units": "s"},
    "presentation_offset_s": {"Description": "PsychoPy timestamp of the first fixation-only flip after stimulation", "Units": "s"},
}


def save_run(events_path: Path, metadata_path: Path, timing_path: Path, rows: list, summary: dict) -> None:
    events_path.parent.mkdir(parents=True, exist_ok=True)
    timing_path.parent.mkdir(parents=True, exist_ok=True)
    with events_path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=EVENT_COLUMNS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    metadata_path.write_text(json.dumps(EVENT_COLUMNS, indent=2) + "\n", encoding="utf-8")
    timing_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Saved events to {events_path}")
    print(f"Saved timing diagnostics to {timing_path}")


def run_experiment(args: argparse.Namespace, repetitions: int) -> int:
    from psychopy import event, gui, logging, monitors, visual

    phase = "Practice" if args.practice else "Main"
    labels = {"Participant ID": args.participant, "Run": args.run}
    dialog = gui.DlgFromDict(labels, title=f"SSVEP Block - {phase}", sortKeys=False)
    if not dialog.OK:
        return 1

    participant = original.sanitize_bids_label(str(labels["Participant ID"]), "sub", "anonymous")
    run_id = original.sanitize_bids_label(str(labels["Run"]), "run", "01")
    if not run_id.isascii() or not run_id.isdigit():
        error = gui.Dlg(title="Invalid Run")
        error.addText("Enter a numeric run label such as 01.")
        error.show()
        return 1

    group = original.counterbalance_group_for_participant(participant)
    conditions = block_order_for_group(group)
    subject = f"sub-{participant}"
    stem = f"{subject}_task-ssvepblock_run-{run_id}"
    events_path = DATA_DIR / subject / "eeg" / f"{stem}_events.tsv"
    metadata_path = events_path.with_suffix(".json")
    timing_path = DATA_DIR / "sourcedata" / subject / f"{stem}_desc-timing_metrics.json"
    if not args.practice and any(path.exists() for path in (events_path, metadata_path, timing_path)):
        error = gui.Dlg(title="Run already exists")
        error.addText("The selected participant and run already have data. Use another run number.")
        error.show()
        return 1

    screen_size = (args.screen_width_px, args.screen_height_px)
    window_size = screen_size if args.fullscreen else (args.window_width_px, args.window_height_px)
    monitor = monitors.Monitor(
        "SSVEP_Block", width=args.display_width_cm, distance=args.viewing_distance_cm,
        verbose=False, autoLog=False,
    )
    monitor.setSizePix(screen_size)
    print(f"Block order for {subject}: " + ", ".join(condition.name for condition in conditions))

    rows = []
    status = "completed"
    runtime_error = None
    trigger_modes = []
    frame_interval_s = None
    refresh_hz = None
    dropped_threshold_s = None
    with ExitStack() as resources:
        marker_senders = []
        parallel_port = None
        if not args.practice and args.send_parallel_triggers:
            from psychopy import parallel

            parallel_port = parallel.ParallelPort(address=args.parallel_address)
            resources.callback(parallel_port.setData, 0)
            parallel_port.setData(0)
            marker_senders.append(parallel_port.setData)
            trigger_modes.append(f"parallel:{args.parallel_address:#x}")
        if not args.practice and args.send_galea_markers:
            galea = GaleaUdpMarkers(args.galea_marker_port)
            resources.callback(galea.close)
            marker_senders.append(galea.send)
            trigger_modes.append(f"galea-udp:{args.galea_marker_port}")
        if not args.practice and args.send_lsl_markers:
            lsl = LslMarkers("ssvepblock", args.lsl_stream_name)
            resources.callback(lsl.close)
            marker_senders.append(lsl.send)
            trigger_modes.append(f"lsl:{args.lsl_stream_name}")

        win = visual.Window(
            size=window_size, fullscr=args.fullscreen, screen=args.screen_index,
            monitor=monitor, units="deg", color=original.BACKGROUND_RGB255, colorSpace="rgb255",
            waitBlanking=True, checkTiming=False, allowGUI=not args.fullscreen, useRetina=True,
        )
        resources.callback(win.close)
        drawable_size = tuple(int(value) for value in win.size)
        framebuffer_size = tuple(int(value) for value in win.frameBufferSize)
        if args.fullscreen:
            screen_size = drawable_size
            monitor.setSizePix(screen_size)
        win.mouseVisible = False
        logging.console.setLevel(logging.WARNING)
        circle = visual.Circle(
            win, radius=STIMULUS_DIAMETER_DEG / 2, pos=CENTER_DEG, units="deg",
            colorSpace="rgb255", fillColor=(original.STATIC_LUMINANCE_RGB255,) * 3,
            lineColor=None, edges=128, autoLog=False,
        )
        fixation = visual.TextStim(
            win, text="+", pos=CENTER_DEG, units="deg", color=original.TEXT_RGB255,
            colorSpace="rgb255", height=original.CENTRAL_FIXATION_HEIGHT_DEG, bold=True,
        )
        instructions = visual.TextStim(
            win, text="Keep your eyes on the central cross.\nPress SPACE to start the experiment.",
            pos=(0, 3), color=original.TEXT_RGB255, colorSpace="rgb255",
            height=original.INSTRUCTION_TEXT_HEIGHT_DEG, wrapWidth=20,
        )

        def check_escape() -> None:
            # Drain other keys without treating them as responses.
            if "escape" in event.getKeys():
                raise KeyboardInterrupt

        def flip_fixation() -> float:
            fixation.draw()
            return float(win.flip())

        def flip_stimulus(frequency_hz: float, frame: int) -> float:
            luminance = original.sine_luminance_rgb255(frequency_hz, frame, refresh_hz)
            circle.fillColor = (luminance,) * 3
            circle.draw()
            fixation.draw()
            return float(win.flip())

        def next_flip_precedes(deadline_s: float) -> bool:
            # Use the refresh closest to the deadline for each transition.
            return last_flip + 1.5 * frame_interval_s < deadline_s

        try:
            instructions.draw()
            fixation.draw()
            win.flip()
            if "escape" in event.waitKeys(keyList=["space", "escape"]):
                return 130

            win.recordFrameIntervals = True
            initial_onset = last_flip = flip_fixation()
            while last_flip < initial_onset + REFRESH_SAMPLE_DURATION_S:
                last_flip = flip_fixation()
                check_escape()

            frame_interval_s = statistics.median(win.frameIntervals)
            refresh_hz = 1 / frame_interval_s
            dropped_threshold_s = 1.5 * frame_interval_s
            win.refreshThreshold = dropped_threshold_s
            print(f"Measured display flip rate: {refresh_hz:.2f} Hz")

            while next_flip_precedes(initial_onset + INITIAL_FIXATION_DURATION_S):
                last_flip = flip_fixation()
                check_escape()

            for block_number, condition in enumerate(conditions, start=1):
                for trial_in_block in range(1, repetitions + 1):
                    for send_marker in marker_senders:
                        win.callOnFlip(send_marker, condition.trigger_code)
                    onset = last_flip = flip_stimulus(condition.frequency_hz, 0)
                    first_stimulus_interval = len(win.frameIntervals)
                    presented_frames = 1
                    if parallel_port is not None:
                        win.callOnFlip(parallel_port.setData, 0)
                    check_escape()

                    while next_flip_precedes(onset + STIMULUS_DURATION_S):
                        # Advance phase by elapsed refresh periods so a missed
                        # refresh does not slow down the flicker.
                        frame = round((last_flip - onset) * refresh_hz) + 1
                        last_flip = flip_stimulus(condition.frequency_hz, frame)
                        presented_frames += 1
                        check_escape()

                    # The first fixation-only flip ends stimulation and starts the ITI.
                    offset = last_flip = flip_fixation()
                    first_onset = rows[0]["presentation_onset_s"] if rows else onset
                    rows.append({
                        "onset": onset - first_onset,
                        "duration": offset - onset,
                        "trial_type": condition.trial_type,
                        "value": condition.trigger_code,
                        "trial_number": len(rows) + 1,
                        "block_number": block_number,
                        "trial_in_block": trial_in_block,
                        "target_frequency_hz": condition.frequency_hz,
                        "target_location": "center",
                        "stimulus_frames": presented_frames,
                        "stimulus_intervals_over_threshold": sum(
                            interval > dropped_threshold_s
                            for interval in win.frameIntervals[first_stimulus_interval:]
                        ),
                        "presentation_onset_s": onset,
                        "presentation_offset_s": offset,
                    })
                    check_escape()
                    while next_flip_precedes(offset + ITI_DURATION_S):
                        last_flip = flip_fixation()
                        check_escape()

            # End the final ITI on the same refresh schedule as earlier ITIs.
            flip_fixation()
        except KeyboardInterrupt:
            status = "interrupted"
        except Exception as exc:
            status = "error"
            runtime_error = exc
        finally:
            win.recordFrameIntervals = False

        intervals = list(win.frameIntervals)

    if not args.practice:
        durations = [row["duration"] for row in rows]
        summary = {
            "participant": participant,
            "run": run_id,
            "task": "ssvepblock",
            "status": status,
            "completed_trials": len(rows),
            "trigger_mode": "+".join(trigger_modes) or "none",
            "design": describe_design(group, repetitions, refresh_hz),
            "display": {
                "screen_size_px": screen_size,
                "requested_window_size_px": window_size,
                "window_size_px": drawable_size,
                "framebuffer_size_px": framebuffer_size,
                "display_width_cm": args.display_width_cm,
                "viewing_distance_cm": args.viewing_distance_cm,
                "fullscreen": args.fullscreen,
                "screen_index": args.screen_index,
                "measured_flip_rate_hz": refresh_hz,
            },
            "mean_stimulation_s": statistics.mean(durations) if durations else None,
            "frame_interval_diagnostics": {
                "recorded_intervals": len(intervals),
                "expected_interval_ms": frame_interval_s * 1000 if frame_interval_s is not None else None,
                "dropped_frame_threshold_ms": dropped_threshold_s * 1000 if dropped_threshold_s is not None else None,
                "intervals_over_threshold": (
                    sum(dt > dropped_threshold_s for dt in intervals)
                    if dropped_threshold_s is not None else None
                ),
                "maximum_interval_ms": max(intervals) * 1000 if intervals else None,
            },
        }
        save_run(events_path, metadata_path, timing_path, rows, summary)
    if runtime_error is not None:
        raise runtime_error
    return 0 if status == "completed" else 130


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--participant", default="debug")
    parser.add_argument("--run", default="01")
    parser.add_argument("--practice", action="store_true", help="one trial per condition, without data or markers")
    parser.add_argument("--validate-only", action="store_true", help="print the block design without opening PsychoPy")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--screen-index", type=int, default=0)
    parser.add_argument("--screen-width-px", type=int, default=original.DEFAULT_SCREEN_SIZE_PX[0])
    parser.add_argument("--screen-height-px", type=int, default=original.DEFAULT_SCREEN_SIZE_PX[1])
    parser.add_argument("--window-width-px", type=int, default=original.DEFAULT_WINDOW_SIZE_PX[0])
    parser.add_argument("--window-height-px", type=int, default=original.DEFAULT_WINDOW_SIZE_PX[1])
    parser.add_argument("--display-width-cm", type=float, default=original.DISPLAY_WIDTH_CM)
    parser.add_argument("--viewing-distance-cm", type=float, default=original.VIEWING_DISTANCE_CM)
    parser.add_argument("--send-parallel-triggers", action="store_true")
    parser.add_argument("--parallel-address", type=lambda address: int(address, 0), default=0x0378)
    parser.add_argument("--send-galea-markers", action="store_true", help="send onset codes to the local Galea GUI")
    parser.add_argument("--galea-marker-port", type=int, default=12340)
    parser.add_argument("--send-lsl-markers", action="store_true", help="publish onset codes on an LSL Markers stream")
    parser.add_argument("--lsl-stream-name", default="GaleaPsychoPyMarkers")
    args = parser.parse_args(argv)
    if not 1 <= args.galea_marker_port <= 65535:
        parser.error("--galea-marker-port must be between 1 and 65535")
    repetitions = original.PRACTICE_TRIALS_PER_TARGET if args.practice else original.MAIN_TRIALS_PER_TARGET
    if args.validate_only:
        participant = original.sanitize_bids_label(args.participant, "sub", "anonymous")
        group = original.counterbalance_group_for_participant(participant)
        print(json.dumps(describe_design(group, repetitions), indent=2))
        return 0
    return run_experiment(args, repetitions)


if __name__ == "__main__":
    sys.exit(main())
