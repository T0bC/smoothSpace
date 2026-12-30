# smoothSpace

[![Latest release](https://img.shields.io/github/v/release/T0bC/smoothSpace?label=release)](https://github.com/T0bC/smoothSpace/releases/latest)
[![License: GPL-3.0](https://img.shields.io/github/license/T0bC/smoothSpace)](LICENSE)
[![Ableton Live 12](https://img.shields.io/badge/Ableton%20Live-12-black)](#requirements)
[![Max for Live](https://img.shields.io/badge/Max%20for%20Live-device-blueviolet)](#requirements)
[![Platform: macOS tested](https://img.shields.io/badge/platform-macOS%20tested-lightgrey)](#requirements)
[![Demo](https://img.shields.io/badge/demo-in%20your%20browser-c76a00)](https://t0bc.github.io/smoothSpace/)

A Max for Live audio effect for Ableton Live 12: make room for a lead or a bass in a pad **without turning the whole pad down**. smoothSpace is a dynamic EQ. **Smooth** turns down frequencies that stick out. **Space** turns down frequencies where another track, the sidechain, is strong.

<p align="center">
  <a href="https://t0bc.github.io/smoothSpace/"><img src="site/media/smoothspace-hero.gif" width="562" alt="The device on a pad and a lead: turning up Smooth cuts the resonances that stick out, then turning up Space ducks the pad where the lead sounds"></a>
</p>

**[Try the demo in your browser](https://t0bc.github.io/smoothSpace/)**: the device's real drawing and engine code on synthesised signals, no Live needed, no sound. **[Download the latest release](https://github.com/T0bC/smoothSpace/releases/latest)**.

## What it does

The device measures the spectrum with an FFT and turns each frequency up or down on its own, not in bands. Because of the FFT it has a fixed latency (see below).

<p align="center">
  <img src="site/media/smoothspace-tour.gif" width="562" alt="Tour of the device: Smooth cuts what sticks out, a node lowers and raises Smooth around it, Space ducks where the sidechain is strong, a range line limits the processed band, and Delta shows only what is removed">
</p>

### Smooth

- **Resonance taming:** cuts what stands out above the smoothed spectrum.
    + Only the overshoot is cut. The rest of the spectrum stays as it is.
    + Turned negative, it boosts what stands out instead.
- **Six nodes:** like the points of an EQ, they set where Smooth acts more and where it acts less.
- **High sample rates:** at 88.2 kHz and above, low resonances are cut less, because the FFT size is fixed.
    + Example: a steady 400 Hz resonance that is cut by about 11 dB at 48 kHz is cut by about 6 dB at 96 kHz and 2.5 dB at 192 kHz.

### Space

- **Unmasking:** ducks the frequencies where a sidechain signal is prominent.
    + Example: a lead sound makes room for itself in a pad.
    + Prominent is judged against a line that falls by 3 dB per octave.
    + Only the sidechain between the two range lines counts, and only there is anything ducked.
    + **Space Focus** sets how prominent a frequency has to be, **Space Width** how far the ducking reaches around it.
    + The sidechain source is chosen with the sidechain routing in the device.
- **High sample rates:** at 88.2 kHz and above, each sidechain peak ducks a wider band, because the FFT size is fixed.
    + Example: with a lead over a pad, the band around 500 Hz was cut by about 6 dB at 96 kHz instead of 2 dB at 48 kHz.

### Delta

- **Listen to what is removed:** plays only the part of the signal that the device cuts out. Useful to hear what Smooth and Space are doing.

### Latency

- Latency of 1984 samples (about 41 ms at 48 kHz), or 2016 samples at a Live buffer size of 32.
- The device reports it to Live, so delay compensation keeps the track in time with the rest of the set. This also works in the frozen device.

## Install

1. Download `smoothSpace.amxd` from the [latest release](https://github.com/T0bC/smoothSpace/releases/latest).
2. Drag it onto a track in Live (or keep it in your User Library).

## Controls

| Control | Range | What it does |
|---|---|---|
| Smooth | -100 to 100 % | How strongly standing-out frequencies are cut; negative values boost them. |
| Spread | 0.25 to 3 octaves | How widely the spectrum is smoothed for the comparison. |
| Focus | 0 to 100 % | Moves the comparison line from the average level towards the peak tops. |
| Attack / Release | 0.5 to 500 ms / 10 to 5000 ms | How fast Smooth reacts and lets go. |
| Space | 0 to 100 % | How strongly the sidechain ducks the signal. |
| Space Focus | 0 to 100 % | Higher values duck only the more prominent sidechain frequencies. |
| Space Width | 0 to 100 % | How far the ducking reaches to each side of a sidechain peak (up to a quarter octave). |
| Space Attack / Space Release | 0.5 to 500 ms / 10 to 5000 ms | How fast Space reacts and lets go. |
| Max Cut / Max Boost | 1 to 24 dB / 0 to 12 dB | The most that is cut or boosted at Mix 100 %; Mix 200 % doubles it. |
| Range Low / Range High | 20 to 20000 Hz | The range lines in the display: Smooth and Space act only between them. If automation crosses them, the band between the two values is used. |
| Mix | 0 to 200 % | How much of the change is applied; above 100 % it is exaggerated. |
| Output | -12 to 12 dB | Output level. |
| Delta | Off / On | Plays only what is removed. |
| Node On | Off / On | Switches one of the six nodes on; nodes 1 and 6 are on by default. |
| Node Type | Low Shelf / Bell / High Shelf | The shape of the node. |
| Node Freq | 20 to 20000 Hz | Where the node sits. |
| Node Amount | -100 to 100 % | Negative values make Smooth act less there, positive values more. |
| Node Q | 0.27 to 5.7 | How narrow the node is. |

## Requirements

- Ableton Live 12 with Max for Live (tested with Live 12.4)
- macOS (Windows and Push 3 standalone untested)

## License

GPL-3.0, see `LICENSE`.

## Releases

Versions are `YYYY.N`; see [Releases](https://github.com/T0bC/smoothSpace/releases) for notes. The device checks once per Live session whether a newer release exists (plain request to the GitHub Releases API, nothing is sent about you).
