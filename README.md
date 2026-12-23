# smotheSpace

A Max for Live audio effect for Ableton Live 12: a dynamic EQ that works on the spectrum band by band. It tames resonances and clears space for other sounds.

**Status: in development. There is no release yet.** The controls and the display are not finished.

## What it does

The device splits the signal into frequency bands, measures each band, and turns down only the bands that need it. It uses an FFT, so it has a fixed latency (see below).

### Smooth

- **Resonance taming:** cuts bands that stick out above the frequency-smoothed spectrum.
    + Only the overshoot is cut. The rest of the spectrum stays as it is.
    + Up to 6 narrow notches follow the strongest peaks they find.

### Space

- **Unmasking:** cuts the bands where a sidechain signal is active.
    + Example: a lead sound makes room for itself in a pad.
    + The sidechain source is chosen with the sidechain routing in the device.

### Delta

- **Listen to what is removed:** plays only the part of the signal that the device cuts out. Useful to hear what Smooth and Space are doing.

### Latency

- Fixed latency of 1984 samples (about 41 ms at 48 kHz).
- The device reports it to Live, so delay compensation keeps the track in time with the rest of the set. This also works in the frozen device.

## Install

There is no release yet. When there is one:

1. Download `smotheSpace.amxd` from the [latest release](https://github.com/T0bC/smotheSpace/releases).
2. Drag it onto a track in Live (or keep it in your User Library).

## Controls

The full set of controls and the spectrum display are in development. This section will be filled when they are in the device.

## Requirements

- Ableton Live 12 with Max for Live (tested with Live 12.4)
- macOS (Windows untested)

## License

GPL-3.0, see `LICENSE`.

## Releases

Versions are `YYYY.N`; see [Releases](https://github.com/T0bC/smotheSpace/releases) for notes. There is no release yet. The device checks once per Live session whether a newer release exists (plain request to the GitHub Releases API, nothing is sent about you).
