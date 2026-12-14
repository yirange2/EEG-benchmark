# Single-target SSVEP blocks

Run from the repository root with the same PsychoPy environment as `02-SSVEP`.

```bash
./psychopy_env/bin/python 02_SSVEP_block/ssvep_block_main.py
```

Enter the participant ID and run number in the dialog. Ask the participant to keep looking at the central cross, then press Space to start the run. The run advances and ends automatically. Escape stops the run and saves trials whose stimulation has finished.

## Experimental design

| Condition | Main trials per block | Stimulation per trial | Onset code |
| --- | ---: | ---: | ---: |
| 12 Hz | 8 | 5 s | 12 |
| 15 Hz | 8 | 5 s | 15 |
| 20 Hz | 8 | 5 s | 20 |
| Static | 8 | 5 s | 1 |

The run starts with 1 s of fixation. Each trial presents a single central circle for 5 s, followed by 1 s of fixation only. A black central cross stays visible over the circle, between trials, and when a new block starts. Participants view the stimuli passively. The main run has 32 trials and takes about 3 minutes 13 seconds after Space.

Each condition occupies one consecutive block. The participant ID assigns one of four orders that balance block position and the preceding condition across groups. Numeric IDs 001–004 use groups 1–4, and the pattern repeats for higher numbers. The same participant keeps the same order across runs. Use `--participant 001 --validate-only` to print an order and reference frame counts at 60 Hz without opening a window.

The circle has a diameter of 6° of visual angle. The background is gray, flicker follows a gray-to-white sinusoid, and the static circle is white. The program estimates the display flip rate from the median flip interval during the first 0.5 s of the initial fixation. It uses flip timestamps to schedule stimulus and fixation durations and advance flicker phase. At a stable 60 Hz, each 5 s stimulus uses approximately 300 frames. At a stable 120 Hz, it uses approximately 600 frames. Display geometry defaults match the windowed `02-SSVEP` setup. Use `--help` for full-screen and calibration options.

## Practice and data

Run the standalone practice script from the repository root.

```bash
./psychopy_env/bin/python 02_SSVEP_block/ssvep_block_practice.py
```

Practice presents one trial per condition with the same timing as the main run. It sends no markers and writes no data. The main script also accepts `--practice`.

Main writes one event row per completed stimulus under `02_SSVEP_block/data/sub-<id>/eeg/`, alongside an events JSON sidecar. The task label is `ssvepblock`. Events record block and trial numbers, frequency, condition code, measured onset and duration, and frame timing. Run-level timing diagnostics, including the measured display flip rate, go under `02_SSVEP_block/data/sourcedata/sub-<id>/`. Use a new run number for each recording.

## EEG markers

Marker output is opt-in. Add `--send-galea-markers` to send condition codes to the local Galea GUI Marker widget via UDP. The default port is 12340 and can be set with `--galea-marker-port`. For a parallel port, add `--send-parallel-triggers --parallel-address 0x0378`. Both send the condition code on the first stimulation flip. The parallel port resets to zero on the next flip.
