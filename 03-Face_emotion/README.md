# N170 face perception — emotional-face variant

## 1. Overview

This is a copy of `03-Face` (the PsychoPy adaptation of the ERP CORE N170 face-perception experiment) in which 20 of the 40 main face images are replaced by fearful (10) and angry (10) KDEF faces. Everything else (timing, task, response mapping, cars, scrambled images) is unchanged, and the display and marker options match the Galea-integrated `03-Face` (fullscreen by default, `--screen-index`, Galea UDP and LSL markers; see `GALEA_INTEGRATION.md`). The original `03-Face` is not modified.
Participants classify intact faces/cars as objects and scrambled images as textures. Stimuli are stored in `03-Face_emotion/stimuli`.

Practice and main are separate programs:

```bash
./psychopy_env/bin/python 03-Face_emotion/n170_emotion_practice.py
./psychopy_env/bin/python 03-Face_emotion/n170_emotion_main.py
```

Before the first run, build the KDEF stimuli (section 5); they are not stored in git.

Both dialogs ask for Participant ID and Run. The default response mapping is `UP` for an intact object and `DOWN` for a texture. Existing main data can be overwritten after confirmation. Press `Escape` to stop.

Adapted from ERP CORE by Emily S. Kappenman and Steven J. Luck under CC BY-SA 4.0; see `ERP_CORE_LICENSE.txt`.
Emotional faces: KDEF (Lundqvist, Flykt & Öhman, 1998), free for non-commercial research only; do not redistribute or publish the images without the copyright holders' written consent.

## 2. Experimental design

- Practice contains 10 trials and creates no data files.
- Main contains 320 trials divided into eight blocks of 40 trials.
- Six conditions: neutral faces, fearful faces, angry faces, cars, scrambled faces, and scrambled cars.
- Every block has 10 cars, 10 scrambled faces, 10 scrambled cars and 10 faces. The 10 faces are 5 neutral + 5 emotional (fearful/angry 3+2 or 2+3, so each pair of blocks has exactly 5 fearful and 5 angry).
- Per run: 40 neutral-face trials (20 images), 20 fearful (10 images), 20 angry (10 images), 80 cars, 80 scrambled faces, 80 scrambled cars. Every image is shown twice, and every image appears once in blocks 1–4 before repeating in blocks 5–8.
- Scrambled faces are still the 40 original ERP CORE scrambles, so they are no longer image-matched to the 20 KDEF faces.
- Each trial presents an image for 300 ms, followed by a white fixation point for a randomly sampled 1100–1300 ms interval.
- The response window begins at image onset and ends with the following interval.
- After each block except the last, there is an unskippable 20 s countdown. Participants may continue resting afterward and press either response key when ready. 

## 3. Triggers

| Condition | Stimulus codes |
| --- | --- |
| Neutral faces | 1–20 |
| Fearful faces | 81–90 |
| Angry faces | 91–100 |
| Cars | 41–80 |
| Scrambled faces | 101–140 |
| Scrambled cars | 141–180 |

| Response | Code |
| --- | ---: |
| Correct | 201 |
| Incorrect | 202 |

The stimulus code is sent on the image-onset flip. The first valid response is
also coded, and each code is reset to 0 on the following display flip.
Parallel-port output is off by default:

```bash
./psychopy_env/bin/python 03-Face_emotion/n170_emotion_main.py \
  --send-parallel-triggers --parallel-address 0x0378
```

Optional marker outputs (main program only; practice sends none), as in `GALEA_INTEGRATION.md`:

```bash
./psychopy_env/bin/python 03-Face_emotion/n170_emotion_main.py --participant pilot01 --run 01 --send-galea-markers
./psychopy_env/bin/python 03-Face_emotion/n170_emotion_main.py --participant pilot01 --run 01 --send-lsl-markers
```

The Galea GUI and LSL markers carry the same codes as the table above. The LSL stream's `task` field is `n170emotion`.

## 4. Data structure

```text
03-Face_emotion/data/
├── dataset_description.json
├── participants.tsv
├── sourcedata/sub-001/
│   └── sub-001_task-n170emotion_run-01_desc-timing_metrics.json
└── sub-001/eeg/
    ├── sub-001_task-n170emotion_run-01_events.tsv
    └── sub-001_task-n170emotion_run-01_events.json
```

Each event row records block and trial number, condition, stimulus file,
stimulus and response codes, response key, accuracy, response time, requested
interval, and measured display timing. The timing file summarizes frame
intervals and image durations. Practice does not save data.

## 5. Face stimuli

- `stimuli/faces/`: 20 neutral ERP CORE faces (every other image of the original sorted list, giving 10 from the female-looking first half and 10 from the male second half) + the 3 practice faces (`back_59–61`). Trigger = position in the natural-sorted list (1–20).
- `stimuli/faces_fear/`: KDEF AF01, AF02, AF06, AF07, AF11, AM01, AM05, AM06, AM09, AM10 (afraid, straight). Triggers 81–90 in that order.
- `stimuli/faces_anger/`: KDEF AF14, AF19, AF20, AF22, AF24, AM13, AM14, AM17, AM20, AM24 (angry, straight). Triggers 91–100 in that order.
- Fearful and angry faces come from 20 different identities (5 women + 5 men each), none repeated across emotions.
- KDEF images were converted to the ERP CORE format by `tools/process_kdef.py`: 68-point landmarks (OpenCV LBF), eyes levelled, face-only oval (jaw contour + forehead arc, no hair/ears), scaled to the ERP CORE oval width (140 px) and position, 184 × 210 px on an RGB (205, 205, 205) background, per-channel colour matched to the mean/SD of the original faces, and face-region mean luminance set to the ERP CORE mean (105.7). Parameters per image are written to `tools/kdef_processing_log.json`.

The KDEF licence forbids redistribution, so `faces_fear/` and `faces_anger/` are excluded from git (`.gitignore`). After obtaining KDEF, rebuild them from the repository root; the script reproduces the images exactly:

```bash
pip install opencv-contrib-python-headless numpy pillow
curl -L -o lbfmodel.yaml https://raw.githubusercontent.com/kurnianggoro/GSOC2017/master/data/lbfmodel.yaml
python 03-Face_emotion/tools/build_kdef_stimuli.py --kdef KDEF_and_AKDEF/KDEF --model lbfmodel.yaml
```

## 6. Display configuration

- Default presentation: fullscreen on display index 0 (`--screen-index N` for another display, `--windowed` for debugging). The timing file records the actual drawable and framebuffer sizes.
- Windowed presentation (`--windowed`): 1100 × 700 px
- macOS scaled resolution: 1470 × 956 px
- Native panel resolution: 2560 × 1664 px
- Active display size: approximately 29.0 × 18.9 cm
- Viewing distance: 40 cm
- Refresh rate: fixed at 60 Hz; not measured by the program
- Retina rendering: enabled
- Background: RGB255 `(100, 100, 100)`
- Image width: 3.32° visual angle, approximately 2.32 cm at 40 cm
- Fixation point: white, 0.15° diameter

Use the command-line display options shown by `--help` when moving the
experiment to another device.
