# smoothSpace

[![Latest release](https://img.shields.io/github/v/release/T0bC/smoothSpace?label=release)](https://github.com/T0bC/smoothSpace/releases/latest)
[![License: GPL-3.0](https://img.shields.io/github/license/T0bC/smoothSpace)](LICENSE)
[![Ableton Live 12](https://img.shields.io/badge/Ableton%20Live-12-black)](#requirements)
[![Max for Live](https://img.shields.io/badge/Max%20for%20Live-device-blueviolet)](#requirements)
[![Platform: macOS tested](https://img.shields.io/badge/platform-macOS%20tested-lightgrey)](#requirements)
[![Demo](https://img.shields.io/badge/demo-in%20your%20browser-c76a00)](https://t0bc.github.io/smoothSpace/)

A Max for Live audio effect for Ableton Live 12: an FFT-based **dynamic EQ** with a **resonance suppressor** (**Smooth**) and a **sidechain spectral ducker** (**Space**), usable together or alone.

<p align="center">
  <a href="https://t0bc.github.io/smoothSpace/"><img src="site/media/smoothspace-tour.gif" width="562" alt="smoothSpace on a pad and a lead: Smooth cuts resonances, a node changes how much Smooth acts around it, Space ducks the pad where the lead sounds, a range line limits the processed band, and Delta plays only what is removed"></a>
</p>

**[Try the demo in your browser](https://t0bc.github.io/smoothSpace/)**: the device's real drawing and engine code on synthesised signals, no Live needed, no sound. **[Download the latest release](https://github.com/T0bC/smoothSpace/releases/latest)**.

## Background

The idea comes from two established plugins. I wanted what they do in one Max for Live device, and did not find one that does both at the same time:
- **Resonance suppression:** [soothe2](https://oeksound.com/plugins/soothe2/) (oeksound).
- **Spectral sidechain ducking:** [Trackspacer](https://www.wavesfactory.com/audio-plugins/trackspacer/) (Wavesfactory).

smoothSpace basically tries to bring both ideas into one device:
- **One engine:** both work on the same FFT, with one shared cut limit, mix and display.
- **Free and open source** (GPL-3.0).

It is its own implementation and not a clone of either plugin.

Other Max for Live devices in this area (I have not tried them):
- **Resonance suppression:** [Boba](https://maxforlive.com/library/device/9429/boba), [Tamer](https://itsjashin6.gumroad.com/l/Tamer) (itsjashin6).
- **Spectral sidechain:** [Anthesis Spectral Sidechain](https://anthesis.gumroad.com/l/spectral-sidechain).

How smoothSpace differs from Tamer, going by its product page (January 2027):
- **Both at once:** Tamer has internal *or* sidechain detection. smoothSpace runs Smooth (own signal) and Space (sidechain) together, each with its own controls.
- **Free and open source:** Tamer is a paid device.

**DISCLAIMER**: This device was built with the help of Claude Code.

## Overview

The signal is analysed with an FFT (2048 samples, 4x overlap). Each frequency bin gets its own gain, there are no fixed bands. Left and right get the same gain.

### Smooth: resonance suppression

- **Reference:** a smoothed curve of the input's own spectrum, recalculated continuously.
    + `Spread` sets how widely it is smoothed, `Focus` moves it from the average level towards the peak tops.
- **Cut:** only what sticks out above the reference is turned down, with a soft knee. A negative `Smooth` boosts it instead.
- **Six nodes:** like the points of an EQ, they set where Smooth acts more and where it acts less.
- **Interactive figures:** [Smooth cuts what sticks out](https://t0bc.github.io/smoothSpace/#fig-smooth), [Nodes](https://t0bc.github.io/smoothSpace/#fig-nodes).

### Space: sidechain spectral ducking

- **Detection:** finds the prominent frequencies of the sidechain, measured against a line that falls by 3 dB per octave.
- **Ducking:** turns down the input at those frequencies only, so a lead or bass gets room without the whole pad getting quieter.
    + `Space Focus` sets how prominent a frequency has to be, `Space Width` how far the ducking reaches around it.
    + Own attack and release.
    + The sidechain source is chosen in the device.
- **Interactive figures:** [the falling line](https://t0bc.github.io/smoothSpace/#fig-line), [the range lines](https://t0bc.github.io/smoothSpace/#fig-range), [Space Width](https://t0bc.github.io/smoothSpace/#fig-width).

### Shared

- **Range:** two lines in the display limit the band in which Smooth and Space act.
- **Max Cut / Max Boost, Mix:** limit and scale the total change.
- **Delta:** plays only what is removed.
- **Latency:** 1984 samples (about 41 ms at 48 kHz), 2016 samples at a Live buffer size of 32. Reported to Live and compensated, also in the frozen device.
- **High sample rates:** the FFT size is fixed, so at 88.2 kHz and above low resonances are cut less and Space ducks wider bands.
    + Smooth on a steady 400 Hz resonance: about 11 dB at 48 kHz, 6 dB at 96 kHz, 2.5 dB at 192 kHz.
    + Space with a lead over a pad, around 500 Hz: about 2 dB at 48 kHz, 6 dB at 96 kHz.

## Install

1. Download `smoothSpace.amxd` from the [latest release](https://github.com/T0bC/smoothSpace/releases/latest).
2. Drag it onto a track in Live (or keep it in your User Library).

## Update check

- Once per Live session the device asks GitHub for the newest smoothSpace release number (plain request; nothing about you or your set is sent).
- Newer release: a dot appears on the info icon in the display; the icon then opens the releases page.
- Offline or no answer: nothing happens.

## Controls

| Control | Range | Effect |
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
