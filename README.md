# Steering a 1x4 patch array with Python

Four 2.45 GHz patches, one port each, and a beam you can point anywhere from -30° to +30° just by changing phases in code. Everything is built, solved and post-processed with PyAEDT in Ansys HFSS Student.

## The array
- Inset-fed patches on FR4 (1.6 mm), spaced 61 mm apart (about half a wavelength)
- Started from my single-patch design, but placing four of them side by side detuned the match (S11 around -2 to -6 dB)
- Retuned L, W and inset depth with Optuna so the worst port is as good as possible: **all four ports now sit between -13.5 and -17 dB**
- Coupling between neighbours: -29.7 dB

## Steering
HFSS solves the array once. After that, each beam direction is just new port phases, with no re-solve needed, so a full sweep takes seconds.

| Target | Beam | Gain |
|---|---|---|
| 0° | 0° | 9.2 dBi |
| ±15° | ±13° | 8.9 dBi |
| ±30° | ±26° | 8.1 dBi |

[Steering](steering.png)

The textbook phase formula falls short at wide angles. Each patch radiates most strongly straight up, which drags the beam back toward broadside.

## Letting the optimizer fix it
I gave Optuna control of all four amplitudes and phases and asked for a beam at +20° with low sidelobes. It landed at **exactly 20.0°** with 8.4 dBi and -12.5 dB sidelobes. The textbook phases peaked closer to 18°.

[Optimized](optimized.png)

## What I took away
- An element that works alone won't necessarily work in an array. Plan to retune.
- The ideal array factor is a good start, not the answer. The element pattern and coupling shift the beam.
- Solve once and steer in post-processing. It's the fastest way to explore a phased array.

## Run it
    pip install -r requirements.txt
    python project4_retune.py   # tune the match (~30 min)
    python project4_array.py    # solve, steer, optimize

Needs Ansys Electronics Desktop (the Student Version works).
