{
    "patcher": {
        "fileversion": 1,
        "appversion": {
            "major": 9,
            "minor": 1,
            "revision": 5,
            "architecture": "x64",
            "modernui": 1
        },
        "classnamespace": "box",
        "rect": [
            100.0,
            100.0,
            800.0,
            580.0
        ],
        "bglocked": 0,
        "openinpresentation": 0,
        "default_fontsize": 12.0,
        "default_fontface": 0,
        "default_fontname": "Arial",
        "gridonopen": 0,
        "gridsize": [
            15.0,
            15.0
        ],
        "gridsnaponopen": 0,
        "objectsnaponopen": 1,
        "statusbarvisible": 2,
        "toolbarvisible": 1,
        "boxanimatetime": 200,
        "enablehscroll": 1,
        "enablevscroll": 1,
        "devicewidth": 0.0,
        "description": "",
        "digest": "",
        "tags": "",
        "style": "",
        "subpatcher_template": "",
        "boxes": [
            {
                "box": {
                    "id": "obj-1",
                    "maxclass": "newobj",
                    "numinlets": 1,
                    "numoutlets": 3,
                    "patching_rect": [
                        30,
                        20,
                        93,
                        23.0
                    ],
                    "text": "fftin~ 1",
                    "outlettype": [
                        "signal",
                        "signal",
                        "signal"
                    ]
                }
            },
            {
                "box": {
                    "id": "obj-2",
                    "maxclass": "newobj",
                    "numinlets": 1,
                    "numoutlets": 3,
                    "patching_rect": [
                        250,
                        20,
                        93,
                        23.0
                    ],
                    "text": "fftin~ 2",
                    "outlettype": [
                        "signal",
                        "signal",
                        "signal"
                    ]
                }
            },
            {
                "box": {
                    "id": "obj-3",
                    "maxclass": "newobj",
                    "numinlets": 1,
                    "numoutlets": 3,
                    "patching_rect": [
                        470,
                        20,
                        93,
                        23.0
                    ],
                    "text": "fftin~ 3",
                    "outlettype": [
                        "signal",
                        "signal",
                        "signal"
                    ]
                }
            },
            {
                "box": {
                    "id": "obj-11",
                    "maxclass": "newobj",
                    "numinlets": 1,
                    "numoutlets": 3,
                    "patching_rect": [
                        580,
                        20,
                        93,
                        23.0
                    ],
                    "text": "fftin~ 4",
                    "outlettype": [
                        "signal",
                        "signal",
                        "signal"
                    ]
                }
            },
            {
                "box": {
                    "id": "obj-4",
                    "maxclass": "newobj",
                    "numinlets": 0,
                    "numoutlets": 1,
                    "outlettype": [
                        ""
                    ],
                    "patching_rect": [
                        690,
                        20,
                        110.0,
                        22.0
                    ],
                    "text": "receive ---engine"
                }
            },
            {
                "box": {
                    "id": "obj-5",
                    "maxclass": "newobj",
                    "numinlets": 0,
                    "numoutlets": 1,
                    "outlettype": [
                        ""
                    ],
                    "patching_rect": [
                        820,
                        20,
                        110.0,
                        22.0
                    ],
                    "text": "receive ---param"
                }
            },
            {
                "box": {
                    "id": "obj-6",
                    "maxclass": "newobj",
                    "numinlets": 2,
                    "numoutlets": 2,
                    "outlettype": [
                        "",
                        ""
                    ],
                    "patching_rect": [
                        820,
                        60,
                        100.0,
                        22.0
                    ],
                    "text": "route outGainDb"
                }
            },
            {
                "box": {
                    "id": "obj-7",
                    "maxclass": "newobj",
                    "numinlets": 9,
                    "numoutlets": 4,
                    "outlettype": [
                        "signal",
                        "signal",
                        "signal",
                        "signal"
                    ],
                    "patcher": {
                        "fileversion": 1,
                        "appversion": {
                            "major": 9,
                            "minor": 1,
                            "revision": 5,
                            "architecture": "x64",
                            "modernui": 1
                        },
                        "classnamespace": "dsp.gen",
                        "rect": [
                            0.0,
                            0.0,
                            520.0,
                            560.0
                        ],
                        "boxes": [
                            {
                                "box": {
                                    "id": "obj-1",
                                    "maxclass": "newobj",
                                    "numinlets": 0,
                                    "numoutlets": 1,
                                    "outlettype": [
                                        ""
                                    ],
                                    "patching_rect": [
                                        50,
                                        14,
                                        28.0,
                                        22.0
                                    ],
                                    "text": "in 1"
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-2",
                                    "maxclass": "newobj",
                                    "numinlets": 0,
                                    "numoutlets": 1,
                                    "outlettype": [
                                        ""
                                    ],
                                    "patching_rect": [
                                        130,
                                        14,
                                        28.0,
                                        22.0
                                    ],
                                    "text": "in 2"
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-3",
                                    "maxclass": "newobj",
                                    "numinlets": 0,
                                    "numoutlets": 1,
                                    "outlettype": [
                                        ""
                                    ],
                                    "patching_rect": [
                                        210,
                                        14,
                                        28.0,
                                        22.0
                                    ],
                                    "text": "in 3"
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-4",
                                    "maxclass": "newobj",
                                    "numinlets": 0,
                                    "numoutlets": 1,
                                    "outlettype": [
                                        ""
                                    ],
                                    "patching_rect": [
                                        290,
                                        14,
                                        28.0,
                                        22.0
                                    ],
                                    "text": "in 4"
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-5",
                                    "maxclass": "newobj",
                                    "numinlets": 0,
                                    "numoutlets": 1,
                                    "outlettype": [
                                        ""
                                    ],
                                    "patching_rect": [
                                        370,
                                        14,
                                        28.0,
                                        22.0
                                    ],
                                    "text": "in 5"
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-6",
                                    "maxclass": "newobj",
                                    "numinlets": 0,
                                    "numoutlets": 1,
                                    "outlettype": [
                                        ""
                                    ],
                                    "patching_rect": [
                                        450,
                                        14,
                                        28.0,
                                        22.0
                                    ],
                                    "text": "in 6"
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-7",
                                    "maxclass": "newobj",
                                    "numinlets": 0,
                                    "numoutlets": 1,
                                    "outlettype": [
                                        ""
                                    ],
                                    "patching_rect": [
                                        530,
                                        14,
                                        28.0,
                                        22.0
                                    ],
                                    "text": "in 7"
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-13",
                                    "maxclass": "newobj",
                                    "numinlets": 0,
                                    "numoutlets": 1,
                                    "outlettype": [
                                        ""
                                    ],
                                    "patching_rect": [
                                        610,
                                        14,
                                        28.0,
                                        22.0
                                    ],
                                    "text": "in 8"
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-14",
                                    "maxclass": "newobj",
                                    "numinlets": 0,
                                    "numoutlets": 1,
                                    "outlettype": [
                                        ""
                                    ],
                                    "patching_rect": [
                                        690,
                                        14,
                                        28.0,
                                        22.0
                                    ],
                                    "text": "in 9"
                                }
                            },
                            {
                                "box": {
                                    "code": "// @include gen/fft_engine.genexpr\n// fft_engine.genexpr  --  gen~ inside pfft~: per-bin Smooth and Space, one real gain per bin, one sample per bin\n//\n// WHAT   Smooth: cut (or boost) bins that stand out of a smoothed reference of the main signal. Space: cut bins where the\n//        sidechain is prominent. Both analyse the mean of the left and right power, act on the STFT frames themselves and\n//        give one real gain per bin for L and R.\n// WHY    The cut follows single partials, the display reference is the one the cuts are made against, and the total cut\n//        is limited in one place.\n// RANGE  the processed band lies between Range Low and Range High; with Low above High (possible by automation) it\n//        is the band between the two values.\n// NEEDS  pfft~ <file> 2048 4 0 1 (full spectrum): a frame is 2048 samples, bin index 0..2047, one sample per bin.\n//        Bins 0..1024 analyse and apply; bins 1025..2047 apply the mirrored gain, and from bin 1026 on the reference\n//        grid is computed there, one grid point per sample (about 720 of the 1022 samples).\n//        The cuts of a frame come from the tables of the previous frame. State relies on one gen~ seeing all frames in order.\n// INPUTS  in1, in2 = left re / im; in3, in4 = right re / im; in5, in6 = sidechain left re / im; in7, in8 = sidechain\n//        right re / im; in9 = bin index.\n//        fftin~ uses its Hann window; a full-scale sine reads 0 dB. in1..in8 are read through clean() (a NaN, Inf or\n//        absurdly large value counts as 0); everything below uses the cleaned copies.\n// OUTPUTS out1, out2 = left re / im; out3, out4 = right re / im (input times the bin gain, or times 1 - gain with Delta).\n//        The Nyquist bin (index 1024) is always 0.\n// BUFFERS metaBuf: frame 4 = audio sample rate (0 or unbound = 48000; the samplerate operator is not the audio rate\n//        inside pfft~). dispBuf: 1025 frames x 4 ch, per bin 0..1024, rewritten every frame:\n//        ch 0 = reference S (dB, full-scale sine = 0), ch 1 = applied Smooth cut (dB, positive = cut, after Mix),\n//        ch 2 = applied Space cut (dB, after Mix); ch 1 + ch 2 = the cut applied to the bin;\n//        ch 3 = Space reduction present in that cut (dB, after Mix): the whole Space cut also where Smooth and Space\n//        together reach Max Cut (ch 2 is then only the remainder), never above the total, never below 0.\n//        Unbound = writes ignored.\n// SPACE  the sidechain is compared with a line that falls 3 dB per octave: every sidechain level is weighted by\n//        +3 dB per octave (0 dB at 1 kHz, held below 40 Hz; table scTilt, built with the other per-bin tables). Per bin:\n//        how far the compared weighted level lies under the frame's loudest weighted bin between Range Low and Range\n//        High (the bins whose cut the range allows; none = no Space). The compared level is the\n//        bin's own; with spaceWidthOct > 0 the larger of that and the peak envelope of the weighted levels on the grid.\n//        The silence gate alone uses the loudest unweighted level of the same bins. All of these come from the previous\n//        frame. A peak just outside a line does not set these maxima, but it still raises levels inside: through its\n//        analysis lobe (two bins), and with a width through the envelope (up to spaceWidthOct away), where it can then\n//        lie above the line and duck fully.\n// PARAMS  see below. With Mix <= 1 the total cut never exceeds maxCutDb (Mix above 1 exaggerates).\n// PARTS   gen/lib/fft_bin.genexpr (analysis + cut of one bin), gen/lib/fft_grid.genexpr (reference and Space\n//        envelope grids), gen/lib/fft_nodes.genexpr (node Param changes), node shapes from gen/lib/nodes.genexpr, knee and\n//        coefficient functions from gen/lib/smooth.genexpr, detail level and attack / release step from\n//        gen/lib/fft_funcs.genexpr, the input cleaning from gen/lib/clean.genexpr, metaBuf frames from gen/lib/meta.genexpr.\n\n// functions (before every declaration and statement)\n// clean.genexpr  --  gen~ part (functions only): replace a broken audio value by silence\n//\n// WHAT   clean(x): NaN, Inf and absurdly large values (1e9 and more, either sign) give 0; every other value passes\n//        unchanged. Full scale is about 512 per FFT bin and 1 in the time domain, so real signals are never touched.\n// WHY    One bad sample must not stay in a state (held peak, attack / release table), and it must become silence, not a\n//        huge burst: hence 0 instead of a clamp to the limit.\n// HOW IT IS USED  functions must come before every statement and declaration: gen/fft_engine.genexpr and gen/io.genexpr\n//        include this file at their top, with the line   // @include gen/lib/clean.genexpr\n\n// x, or 0 if x is NaN, Inf or out of any sensible range\nclean(x) {\n    // fixnan first, so the comparison never sees NaN; fixnan may let Inf pass, the magnitude test catches it\n    y = fixnan(x);\n    return (abs(y) < 1000000000) ? y : 0;\n}\n// nodes.genexpr  --  gen~ part (functions only): shape of one EQ-node weight curve\n//\n// WHAT   nodeShape(kind, hz, nodeHz, width) = 0..1 weight contribution of one node at frequency hz (Hz).\n//          kind 0 = low shelf: 1 below the node, smoothstep down to 0 across `width` octaves centred on nodeHz\n//          kind 1 = bell: Gaussian in octaves, sigma = width / 2\n//          kind 2 = high shelf: mirror of the low shelf\n//        The caller scales it by the node amount, sums the nodes, adds 1 and clamps to 0..2 (see gen/lib/fft_bin.genexpr).\n// WHY    The bin weights follow the node curves the view draws, so the same formula is kept in one small function.\n// HOW IT IS USED  functions must come before every statement and declaration: gen/fft_engine.genexpr includes this file near its\n//        top, with the line   // @include gen/lib/nodes.genexpr\n\n// shape value 0..1 of one node (kind 0 low shelf, 1 bell, 2 high shelf) at frequency hz\nnodeShape(kind, hz, nodeHz, width) {\n    d = log2(hz / nodeHz);\n    bell = exp(-0.5 * pow(d / (width * 0.5), 2));\n    t = clamp(d / width + 0.5, 0, 1);\n    shelf = t * t * (3 - 2 * t);\n    return (kind < 0.5) ? 1 - shelf : ((kind < 1.5) ? bell : shelf);\n}\n// smooth.genexpr  --  gen~ part (functions only): knee and attack / release coefficient of the smoothing control\n//\n// WHAT   kneeDb(ov, thr): soft threshold on the overshoot ov (dB): 0 for ov <= 0, quadratic ov^2 / (4 thr) up to ov = 2 thr, then\n//        ov - thr (continuous in value and slope).\n//        arCoef(ms, fs, hopSamples): one-pole coefficient 1 - exp(-hopSamples / (fs * ms * 0.001)) for a time\n//        constant of ms milliseconds that is stepped once every hopSamples samples.\n// WHY    Small pure functions keep the engine code readable and testable on their own.\n// HOW IT IS USED  functions must come before every statement and declaration: gen/fft_engine.genexpr includes this file near its\n//        top, with the line   // @include gen/lib/smooth.genexpr\n\n// soft threshold on the overshoot ov: 0 at ov <= 0, ov^2 / (2 * 2 thr) up to ov = 2 thr, ov - thr above\n// (the argument must not be called e: gen~ reads e as the constant 2.718...)\nkneeDb(ov, thr) {\n    kneeEnd = 2 * thr;\n    return (ov <= 0) ? 0 : ((ov >= kneeEnd) ? ov - thr : ov * ov / (2 * max(kneeEnd, 0.000000000001)));\n}\n\n// one-pole coefficient for time constant ms, updated every hopSamples samples at sample rate fs\narCoef(ms, fs, hopSamples) {\n    return 1 - exp(-hopSamples / (fs * ms * 0.001));\n}\n// fft_funcs.genexpr  --  gen~ part (functions only): detail level and attack / release step of the FFT engine\n//\n// WHAT   detailDb(left, centre, right, fullScale): [1 2 1] / 4 over the power of three neighbouring bins, in dB relative\n//        to fullScale, floored at -120 dB.\n//        followStep(state, target, rising, attackCoef, releaseCoef): one hop of a cut state towards its target, with the\n//        attack coefficient if rising is true, else the release coefficient; within 0.0001 dB it lands on the target.\n// WHY    Both are used for two signal paths (main / sidechain, Smooth / Space).\n// HOW IT IS USED  functions must come before every statement and declaration: gen/fft_engine.genexpr includes this file near\n//        its top, with the line   // @include gen/lib/fft_funcs.genexpr\n\n// level in dB of the bin in the middle of three neighbouring bin powers\ndetailDb(left, centre, right, fullScale) {\n    return 10 * log10(max((0.25 * left + 0.5 * centre + 0.25 * right) / fullScale, 0.000000000001));\n}\n\n// the cut state after one attack or release step; snapping makes a release end at exactly the target\nfollowStep(state, target, rising, attackCoef, releaseCoef) {\n    next = state + (rising ? attackCoef : releaseCoef) * (target - state);\n    return (abs(target - next) < 0.0001) ? target : next;\n}\n\n// smoothstep 0..1 of t\nsmooth01(t) {\n    c = clamp(t, 0, 1);\n    return c * c * (3 - 2 * c);\n}\n\nParam smoothAmt(0.5, min=-1, max=1);        // Smooth: > 0 cuts overshoots, < 0 boosts\nParam spreadOct(1, min=0.25, max=3);        // Spread: width of the reference smoothing (octaves)\nParam focusAmt(0.5, min=0, max=1);          // Focus: 0 = mean reference, 1 = line through the peak tops\nParam attackMs(5, min=0.5, max=500);        // Smooth attack time constant\nParam releaseMs(120, min=10, max=5000);     // Smooth release time constant\nParam spaceAmt(0.5, min=0, max=1);          // Space amount\nParam spaceAttackMs(10, min=0.5, max=500);  // Space attack\nParam spaceReleaseMs(100, min=10, max=5000);// Space release\nParam spaceWidthOct(0, min=0, max=0.25);    // Space reach to each side of a sidechain peak (octaves), 0 = none\nParam spaceNoneAtDb(18, min=6, max=48);     // no Space where the sidechain is this far under the falling line\nParam spaceFullAtDb(12, min=0, max=42);     // full Space where it is within this of the line\nParam maxCutDb(12, min=1, max=24);          // Max Cut (also scales Space)\nParam maxBoostDb(6, min=0, max=12);         // Max Boost (limit for negative Smooth)\nParam mixAmt(1, min=0, max=2);              // Mix (above 1 = exaggerate)\n// the processed band runs from the smaller to the larger of these two\nParam rangeLoHz(20, min=20, max=20000);     // Range Low\nParam rangeHiHz(20000, min=20, max=20000);  // Range High\nParam deltaOn(0, min=0, max=1);             // 1 = output what is cut\n// nodes 1..6: On, Type (0 low shelf, 1 bell, 2 high shelf), Freq Hz, Amount -1..1, Width octaves\nParam n1On(1), n1Type(0), n1Freq(60, min=20, max=20000), n1Amt(0, min=-1, max=1), n1Width(1, min=0.25, max=4);\nParam n2On(0), n2Type(1), n2Freq(200, min=20, max=20000), n2Amt(0, min=-1, max=1), n2Width(1, min=0.25, max=4);\nParam n3On(0), n3Type(1), n3Freq(800, min=20, max=20000), n3Amt(0, min=-1, max=1), n3Width(1, min=0.25, max=4);\nParam n4On(0), n4Type(1), n4Freq(3000, min=20, max=20000), n4Amt(0, min=-1, max=1), n4Width(1, min=0.25, max=4);\nParam n5On(0), n5Type(1), n5Freq(8000, min=20, max=20000), n5Amt(0, min=-1, max=1), n5Width(1, min=0.25, max=4);\nParam n6On(1), n6Type(2), n6Freq(16000, min=20, max=20000), n6Amt(0, min=-1, max=1), n6Width(1, min=0.25, max=4);\nBuffer metaBuf;\nBuffer dispBuf;\n\n// per bin\nData mainLevelDbTab(1025); // main detail level, dB\nData scWeightedDbTab(1025); // sidechain detail level plus its weight, dB\nData scTilt(1025);         // weight of the sidechain level: TILT_DB per octave from 1 kHz\nData gridPos(1025);        // position of the bin on the 1/12 octave grid\nData wnode(1025);          // node weight\nData smoothCutState(1025); // Smooth cut after attack / release\nData spaceCutState(1025);  // Space cut after attack / release\nData gainTab(1025);        // gain, read back for the mirrored upper half\n// per grid point (120 = 10 octaves from 20 Hz)\nData envM(120);            // main peak envelope\nData envSc(120);           // sidechain peak envelope, dB (built only with a width)\nData envLimited(120);      // main envelope limited to 3 dB over its mean\nData envSoftExp(120);      // exp(0.8 (envLimited - max)) for the soft peak top\nData refGrid(120);         // reference S\nData kern(120);            // Gaussian weight over the grid distance\nData kRow(120);            // row sums of the kernel\nData ndLast(30);           // node Params the weights were built from\nData ndNow(30);\n\nHistory fsHz(48000);         // audio sample rate\nHistory srTab(-1);         // rate the per-bin tables were built for\nHistory rebuildTables(0);  // 1 = rebuild grid positions and node weights during this frame\nHistory scOn(0);           // Space is running this frame\nHistory ready(0);          // 1 once the grid holds a result\nHistory gridJob(6);        // grid job: 0 kernel, 1 kernel rows, 2 envelopes, 3 mean, 4 soft-top terms, 5 reference, 6 idle\nHistory gridIdx(0);\nHistory kRad(1);           // kernel radius in grid points\nHistory spreadBuilt(-1);\nHistory envMax(-120);\nHistory envTop(-120);\nHistory scMax(-120);       // loudest weighted sidechain bin of the frame, collected during bins 0..1025\nHistory scMaxPrev(-120);   // loudest weighted sidechain bin of the previous frame\nHistory rawMax(-120);      // the same two for the unweighted level (silence gate)\nHistory rawMaxPrev(-120);\nHistory binLo(0), binHi(1024);     // first and last bin inside Range Low .. Range High\nHistory envWidthOct(0);    // width the sidechain envelope was built with (0 = not built)\nHistory smoothAttackCoef(0), smoothReleaseCoef(0), spaceAttackCoef(0), spaceReleaseCoef(0);\nHistory attackMsBuilt(-1), releaseMsBuilt(-1), spaceAttackMsBuilt(-1), spaceReleaseMsBuilt(-1), coefRateHz(-1);\nHistory mainPow1(0), mainPow2(0);                                // main power of the last two bins\nHistory scPow1(0), scPow2(0);                                    // sidechain power of the last two bins\nHistory targetAbsPrev(0), targetAbsHere(0), targetAbsNext(0);    // |Smooth cut target| of bins bin-1, bin, bin+1\nHistory spaceTargetHere(0), spaceTargetNext(0);                  // Space target of bins bin, bin+1\nHistory refHere(0), refNext(0);                                  // reference of bins bin, bin+1\n\n// meta.genexpr  --  gen~ part: frame numbers of metaBuf (---meta), shared by the gen~ that write and read it\n//\n// WHAT   One name per frame: peak levels of the main and sidechain inputs, and the audio sample rate.\n// HOW IT IS USED  included after the declarations by gen/io.genexpr (writes all frames) and gen/fft_engine.genexpr (reads\n//        the sample rate), with the line   // @include gen/lib/meta.genexpr\n\nMETA_MAIN_L = 0;           // main peak, left\nMETA_MAIN_R = 1;           // main peak, right\nMETA_SC_L = 2;             // sidechain peak, left\nMETA_SC_R = 3;             // sidechain peak, right\nMETA_SAMPLE_RATE = 4;      // audio sample rate, Hz\n\nframeSize = 2048;          // pfft~ FFT size\nnBins = 1025;              // bins 0 .. Nyquist (frameSize / 2 + 1)\nnG = 120;                  // grid points\nGRID_IDLE = 6;             // gridJob value after the last grid job\nnNodes = 6;\nnodeVals = 5;              // values per node in ndNow / ndLast: on, type, freq, amount, width\nhop = 512;                 // samples between frames (frameSize / 4)\nthrDb = 1.5;               // knee threshold\ntopP = 0.8;                // soft peak-top sharpness, 1 / dB\noffDb = 1;                 // the reference is lowered by this much\nTILT_DB = 3;               // fall of the Space comparison line, dB per octave\nsilentDb = -110;           // a bin at or under this level counts as digital silence: no Smooth cut\ngateOffDb = -70;           // silence gate: no Space where the loudest sidechain bin is at this level,\ngateSpanDb = 30;           // fully open this far above it\npresenceOffDb = -85;       // presence: no Space on a main bin at this level,\npresenceSpanDb = 15;       // full Space this far above it\n\n// the input frames without broken values: left, right, sidechain (re / im)\nlRe = clean(in1);\nlIm = clean(in2);\nrRe = clean(in3);\nrIm = clean(in4);\nscLRe = clean(in5);\nscLIm = clean(in6);\nscRRe = clean(in7);\nscRIm = clean(in8);\n\nbin = in9;\nif (bin == 0) {\n    // once per frame: sample rate, node Params, attack / release\n    fsHz = peek(metaBuf, META_SAMPLE_RATE, 0);\n    if (fsHz <= 0) {\n        fsHz = 48000;\n    }\n    scOn = spaceAmt > 0;\n    scMaxPrev = scMax;\n    scMax = -120;\n    rawMaxPrev = rawMax;\n    rawMax = -120;\n    binLo = ceil(min(rangeLoHz, rangeHiHz) * frameSize / fsHz);\n    binHi = floor(max(rangeLoHz, rangeHiHz) * frameSize / fsHz);\n    rebuildTables = (fsHz != srTab);\n    srTab = fsHz;\n    // fft_nodes.genexpr  --  gen~ part: notices a node Param change, once per frame\n    //\n    // WHAT   Copies the 30 node Params (nNodes x nodeVals: on, type, freq, amount, width per node) into ndNow; any difference to ndLast sets\n    //        rebuildTables = 1 so that fft_bin.genexpr recomputes the per-bin weights during this frame (one bin per sample).\n    // HOW IT IS USED  included by gen/fft_engine.genexpr inside its frame-start block.\n\n    poke(ndNow, n1On, 0);\n    poke(ndNow, n1Type, 1);\n    poke(ndNow, n1Freq, 2);\n    poke(ndNow, n1Amt, 3);\n    poke(ndNow, n1Width, 4);\n    poke(ndNow, n2On, 5);\n    poke(ndNow, n2Type, 6);\n    poke(ndNow, n2Freq, 7);\n    poke(ndNow, n2Amt, 8);\n    poke(ndNow, n2Width, 9);\n    poke(ndNow, n3On, 10);\n    poke(ndNow, n3Type, 11);\n    poke(ndNow, n3Freq, 12);\n    poke(ndNow, n3Amt, 13);\n    poke(ndNow, n3Width, 14);\n    poke(ndNow, n4On, 15);\n    poke(ndNow, n4Type, 16);\n    poke(ndNow, n4Freq, 17);\n    poke(ndNow, n4Amt, 18);\n    poke(ndNow, n4Width, 19);\n    poke(ndNow, n5On, 20);\n    poke(ndNow, n5Type, 21);\n    poke(ndNow, n5Freq, 22);\n    poke(ndNow, n5Amt, 23);\n    poke(ndNow, n5Width, 24);\n    poke(ndNow, n6On, 25);\n    poke(ndNow, n6Type, 26);\n    poke(ndNow, n6Freq, 27);\n    poke(ndNow, n6Amt, 28);\n    poke(ndNow, n6Width, 29);\n    for (i = 0; i < nNodes * nodeVals; i += 1) {\n        ndV = peek(ndNow, i);\n        ndO = peek(ndLast, i);\n        if (ndV != ndO) {\n            rebuildTables = 1;\n            poke(ndLast, ndV, i);\n        }\n    }\n    if (attackMs != attackMsBuilt || releaseMs != releaseMsBuilt || spaceAttackMs != spaceAttackMsBuilt || spaceReleaseMs != spaceReleaseMsBuilt || fsHz != coefRateHz) {\n        smoothAttackCoef = arCoef(attackMs, fsHz, hop);\n        smoothReleaseCoef = arCoef(releaseMs, fsHz, hop);\n        spaceAttackCoef = arCoef(spaceAttackMs, fsHz, hop);\n        spaceReleaseCoef = arCoef(spaceReleaseMs, fsHz, hop);\n        attackMsBuilt = attackMs;\n        releaseMsBuilt = releaseMs;\n        spaceAttackMsBuilt = spaceAttackMs;\n        spaceReleaseMsBuilt = spaceReleaseMs;\n        coefRateHz = fsHz;\n    }\n}\n\n// fft_bin.genexpr  --  gen~ part: analysis and cut of one bin (runs at bins 0..1025, one sample per bin)\n//\n// WHAT   At bin index `bin`:\n//        1. detail level at bin-1: [1 2 1] / 4 over the mean of the left and right power, dB, full-scale sine = 0 dB\n//           (bin 1025 of the full spectrum mirrors bin 1023). It overwrites the table of the previous frame behind the read position; the\n//           sidechain level is stored with its weight scTilt (built in step 2 at least one sample before). The loudest\n//           weighted and unweighted sidechain level are collected from the bins binLo..binHi (inside the range lines).\n//        2. targets of bin j = bin+1 (and 0 at bin = 0) from the previous frame: knee of level - reference times Smooth and\n//           node weight, clamped; Space = activity x presence of the main bin x Space x Max Cut; activity = smoothstep of\n//           the compared weighted sidechain level's distance under that weighted maximum (none at spaceNoneAtDb, full at\n//           spaceFullAtDb) x gate on the unweighted maximum (-70..-40 dB). scWeightedDbTab[j] is read ahead of the write\n//           position: previous frame.\n//        3. for bin `bin`: Smooth target widened to the largest of bins bin-1..bin+1, attack / release per\n//           hop for both paths,\n//           total = clamp(sum, -Max Boost, Max Cut) x Mix, 0 outside Range (the band between Range Low and Range High,\n//           whichever of the two is lower); Space reduction present in the\n//           total = the Space cut, not above the total before Mix and not below 0, x Mix; gain into gainTab, values into dispBuf\n// HOW IT IS USED  included by gen/fft_engine.genexpr after its frame-start block.\n//        Needs in the including file: the cleaned inputs lRe, lIm, rRe, rIm, scLRe, scLIm, scRRe, scRIm.\n\nfullScale = 163840;        // 0.625 (frameSize / 4)^2: detail power of a full-scale sine at its peak bin\n// step 1: detail level. Runs one bin past Nyquist (bin = nBins), which completes the level of the Nyquist bin\nif (bin <= nBins) {\n    // mean of left and right power: no phase relation between the sides cancels anything\n    mainPow0 = 0.5 * (lRe * lRe + lIm * lIm + rRe * rRe + rIm * rIm);\n    scPow0 = 0.5 * (scLRe * scLRe + scLIm * scLIm + scRRe * scRRe + scRIm * scRIm);\n    if (bin >= 1) {\n        // bin 0 mirrors bin 1 on its left\n        mainPowLeft = (bin == 1) ? mainPow0 : mainPow2;\n        mainLevelDb = detailDb(mainPowLeft, mainPow1, mainPow0, fullScale);\n        poke(mainLevelDbTab, mainLevelDb, bin - 1);\n        if (scOn) {\n            scPowLeft = (bin == 1) ? scPow0 : scPow2;\n            scLevelDb = detailDb(scPowLeft, scPow1, scPow0, fullScale);\n            wlv = scLevelDb + peek(scTilt, bin - 1);\n            poke(scWeightedDbTab, wlv, bin - 1);\n            // the two maxima: bins inside the range lines only\n            if (bin - 1 >= binLo && bin - 1 <= binHi) {\n                rawMax = max(rawMax, scLevelDb);\n                scMax = max(scMax, wlv);\n            }\n        }\n    }\n    mainPow2 = mainPow1;\n    mainPow1 = mainPow0;\n    scPow2 = scPow1;\n    scPow1 = scPow0;\n}\n\nif (bin < nBins) {\n    if (bin == 0) {\n        targetAbsHere = 0;\n        targetAbsNext = 0;\n    }\n    // step 2: targets of bin j = bin + 1 (at bin 0 also of bin 0)\n    jFrom = (bin == 0) ? 0 : bin + 1;\n    for (j = jFrom; j <= bin + 1; j += 1) {\n        smoothTargetDb = 0;\n        spaceTargetDb = 0;\n        sRef = 0;\n        if (j < nBins) {\n            hz = j * fsHz / frameSize;\n            if (rebuildTables) {\n                poke(gridPos, clamp(log2(max(hz, 0.001) / 20) * 12, 0, nG - 1), j);\n                poke(scTilt, TILT_DB * log2(max(hz, 40) / 1000), j);\n                wAcc = 0;\n                for (nn = 0; nn < nNodes; nn += 1) {\n                    ndOn = peek(ndLast, nn * nodeVals);\n                    if (ndOn > 0.5) {\n                        ndK = peek(ndLast, nn * nodeVals + 1);\n                        ndF = peek(ndLast, nn * nodeVals + 2);\n                        ndA = peek(ndLast, nn * nodeVals + 3);\n                        ndW = peek(ndLast, nn * nodeVals + 4);\n                        hzF = max(hz, 0.001);\n                        ndS = nodeShape(ndK, hzF, ndF, ndW);\n                        wAcc += ndA * ndS;\n                    }\n                }\n                poke(wnode, clamp(1 + wAcc, 0, 2), j);\n            }\n            u = peek(gridPos, j);\n            gLo = min(floor(u), nG - 2);\n            fr = u - gLo;\n            sRef = peek(refGrid, gLo) * (1 - fr) + peek(refGrid, gLo + 1) * fr;\n            binLevelDb = peek(mainLevelDbTab, j);\n            // digital silence gives no cut\n            if (ready && binLevelDb > silentDb) {\n                over = binLevelDb - sRef;\n                kn = kneeDb(over, thrDb);\n                wj = peek(wnode, j);\n                smoothTargetDb = clamp(smoothAmt * wj * kn, -maxBoostDb, maxCutDb);\n            }\n            if (ready && scOn) {\n                scCompareDb = peek(scWeightedDbTab, j);\n                if (envWidthOct > 0) {\n                    scCompareDb = max(scCompareDb, peek(envSc, gLo) * (1 - fr) + peek(envSc, gLo + 1) * fr);\n                }\n                fullAtDb = min(spaceFullAtDb, spaceNoneAtDb - 0.1);\n                activity = smooth01((spaceNoneAtDb - (scMaxPrev - scCompareDb)) / (spaceNoneAtDb - fullAtDb)) * smooth01((rawMaxPrev - gateOffDb) / gateSpanDb);\n                spaceTargetDb = spaceAmt * maxCutDb * activity * smooth01((binLevelDb - presenceOffDb) / presenceSpanDb);\n            }\n        }\n        targetAbsPrev = targetAbsHere;\n        targetAbsHere = targetAbsNext;\n        targetAbsNext = abs(smoothTargetDb);\n        spaceTargetHere = spaceTargetNext;\n        spaceTargetNext = spaceTargetDb;\n        refHere = refNext;\n        refNext = sRef;\n    }\n\n    // step 3: cut of this bin. Smooth target = the largest of bins bin-1 .. bin+1\n    wide = max(targetAbsPrev, max(targetAbsHere, targetAbsNext)) * sign(smoothAmt);\n    smoothCutDb = 0;\n    spaceCutDb = 0;\n    appliedCutDb = 0;\n    shownSmoothDb = 0;\n    shownDuckDb = 0;\n    hzK = bin * fsHz / frameSize;\n    if (hzK >= min(rangeLoHz, rangeHiHz) && hzK <= max(rangeLoHz, rangeHiHz)) {\n        smoothCutDb = fixnan(peek(smoothCutState, bin)); // a NaN in the state is dropped, not kept for ever\n        // Smooth attacks when the cut or boost gets stronger (magnitudes compared)\n        smoothRising = abs(wide) > abs(smoothCutDb);\n        smoothCutDb = followStep(smoothCutDb, wide, smoothRising, smoothAttackCoef, smoothReleaseCoef);\n        spaceCutDb = fixnan(peek(spaceCutState, bin));\n        // Space only cuts: it attacks when the cut gets larger\n        spaceRising = spaceTargetHere > spaceCutDb;\n        spaceCutDb = followStep(spaceCutDb, spaceTargetHere, spaceRising, spaceAttackCoef, spaceReleaseCoef);\n        // limit the sum, apply Mix, split it into the parts the display shows\n        limitedCutDb = clamp(smoothCutDb + spaceCutDb, -maxBoostDb, maxCutDb);\n        appliedCutDb = limitedCutDb * mixAmt;\n        shownDuckDb = max(0, min(spaceCutDb, limitedCutDb)) * mixAmt;\n        shownSmoothDb = clamp(smoothCutDb, -maxBoostDb, maxCutDb) * mixAmt;\n    }\n    // keep the states, publish gain and display values\n    poke(smoothCutState, smoothCutDb, bin);\n    poke(spaceCutState, spaceCutDb, bin);\n    gNew = 1;\n    if (appliedCutDb != 0) {\n        gNew = dbtoa(-appliedCutDb);\n    }\n    poke(gainTab, gNew, bin);\n    poke(dispBuf, refHere, bin, 0);\n    poke(dispBuf, shownSmoothDb, bin, 1);\n    poke(dispBuf, appliedCutDb - shownSmoothDb, bin, 2);\n    poke(dispBuf, shownDuckDb, bin, 3);\n}\n// fft_grid.genexpr  --  gen~ part: reference and Space envelope on the 1/12 octave grid, one grid point per sample\n//\n// WHAT   Starts at bin nBins + 1 = 1026 (all levels of the frame are known) and runs in the upper half of the spectrum:\n//        job 0 / 1  Gaussian kernel (sigma = Spread / 2 oct) and row sums over the radius where it is at least\n//                   1e-6 (the radius the means use), after a Spread change\n//        job 2      peak envelopes: main = largest level within +-max(1/6 oct, 60 Hz); sidechain (weighted levels, only\n//                   with spaceWidthOct > 0) = largest of the level at the grid frequency (between its two bins) and the bins\n//                   within +-(2^spaceWidthOct - 1) x that frequency\n//        job 3      main envelope floored 40 dB under its maximum and limited to 3 dB over its Gaussian mean\n//        job 4      soft peak-top terms\n//        job 5      reference = mean + Focus x (soft top - mean) - 1 dB\n// HOW IT IS USED  included by gen/fft_engine.genexpr after gen/lib/fft_bin.genexpr; results are used in the next frame.\n\nif (bin == nBins + 1) {\n    gridJob = 2;\n    if (spreadOct != spreadBuilt) {\n        gridJob = 0;\n        spreadBuilt = spreadOct;\n        kRad = 1;\n    }\n    gridIdx = 0;\n    envMax = -120;\n    envTop = -120;\n    envWidthOct = scOn ? spaceWidthOct : 0; // no sidechain envelope while Space is off\n} else if (bin > nBins + 1 && gridJob < GRID_IDLE) {\n    i = gridIdx;\n    if (gridJob == 0) {\n        dOct = i / 12 / (max(spreadOct, 0.001) * 0.5);\n        kw = exp(-0.5 * dOct * dOct);\n        if (kw >= 0.000001) {\n            kRad = max(kRad, i);\n        } else if (kw < 0.000000000000000000000000000001) {\n            kw = 0;\n        }\n        poke(kern, kw, i);\n    } else if (gridJob == 1) {\n        acc = 0;\n        for (j = max(0, i - kRad); j <= min(nG - 1, i + kRad); j += 1) {\n            acc += peek(kern, abs(i - j));\n        }\n        poke(kRow, acc, i);\n    } else if (gridJob == 2) {\n        gridHz = 20 * pow(2, i / 12);\n        binHz = fsHz / frameSize;\n        halfW = max(gridHz * (pow(2, 1 / 6) - 1), 60);\n        lo = clamp(ceil((gridHz - halfW) / binHz), 0, nBins - 1);\n        hi = clamp(floor((gridHz + halfW) / binHz), lo, nBins - 1);\n        top = -200;\n        for (j = lo; j <= hi; j += 1) {\n            top = max(top, peek(mainLevelDbTab, j));\n        }\n        poke(envM, top, i);\n        envMax = max(envMax, top);\n        if (scOn && envWidthOct > 0) {\n            halfW = gridHz * (pow(2, envWidthOct) - 1);\n            x = min(gridHz / binHz, nBins - 1);\n            xLo = min(floor(x), nBins - 2);\n            top = peek(scWeightedDbTab, xLo) * (xLo + 1 - x) + peek(scWeightedDbTab, xLo + 1) * (x - xLo);\n            lo = max(ceil((gridHz - halfW) / binHz), 0);\n            hi = min(floor((gridHz + halfW) / binHz), nBins - 1);\n            for (j = lo; j <= hi; j += 1) {\n                top = max(top, peek(scWeightedDbTab, j));\n            }\n            poke(envSc, top, i);\n        }\n    } else if (gridJob == 3) {\n        floorDb = envMax - 40;\n        acc = 0;\n        for (j = max(0, i - kRad); j <= min(nG - 1, i + kRad); j += 1) {\n            v = max(peek(envM, j), floorDb);\n            acc += peek(kern, abs(i - j)) * v;\n        }\n        kernelSum = peek(kRow, i);\n        v = max(peek(envM, i), floorDb);\n        v = min(v, acc / kernelSum + 3);\n        poke(envLimited, v, i);\n        envTop = max(envTop, v);\n    } else if (gridJob == 4) {\n        poke(envSoftExp, exp(topP * (peek(envLimited, i) - envTop)), i);\n    } else {\n        acc = 0;\n        soft = 0;\n        for (j = max(0, i - kRad); j <= min(nG - 1, i + kRad); j += 1) {\n            kw = peek(kern, abs(i - j));\n            acc += kw * peek(envLimited, j);\n            soft += kw * peek(envSoftExp, j);\n        }\n        // quiet neighbourhood: the soft top then needs the far tail of the kernel too (a loud peak octaves away counts)\n        if (soft < 0.001 * peek(kRow, i)) {\n            soft = 0;\n            for (j = 0; j < nG; j += 1) {\n                soft += peek(kern, abs(i - j)) * peek(envSoftExp, j);\n            }\n        }\n        kernelSum = peek(kRow, i);\n        gMean = acc / kernelSum;\n        refDb = gMean;\n        if (focusAmt > 0) {\n            refDb = gMean + focusAmt * (log(max(soft / kernelSum, 0.000000000000000000000000000001)) / topP + envTop - gMean);\n        }\n        poke(refGrid, refDb - offDb, i);\n    }\n    gridIdx = gridIdx + 1;\n    if (gridIdx >= nG) {\n        gridIdx = 0;\n        gridJob = gridJob + 1;\n        if (gridJob >= GRID_IDLE) {\n            ready = 1;\n        }\n    }\n}\n\n// gain of this bin (mirrored above Nyquist); Delta = what the gain removes\ng = (bin < nBins) ? peek(gainTab, bin) : peek(gainTab, frameSize - bin);\nmul = (deltaOn > 0.5) ? 1 - g : g;\n// the Nyquist bin (nBins - 1) is output as zero: pfft~ (full spectrum) adds its real part onto bin 0, so content at half\n// the sample rate would come back as very low frequencies at the same level\nmul = (bin == nBins - 1) ? 0 : mul;\nout1 = lRe * mul;\nout2 = lIm * mul;\nout3 = rRe * mul;\nout4 = rIm * mul;\n",
                                    "fontface": 0,
                                    "fontname": "<Monospaced>",
                                    "fontsize": 12.0,
                                    "id": "obj-8",
                                    "maxclass": "codebox",
                                    "numinlets": 9,
                                    "numoutlets": 4,
                                    "outlettype": [
                                        "",
                                        "",
                                        "",
                                        ""
                                    ],
                                    "patching_rect": [
                                        50.0,
                                        100.0,
                                        400.0,
                                        300.0
                                    ]
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-9",
                                    "maxclass": "newobj",
                                    "numinlets": 1,
                                    "numoutlets": 0,
                                    "patching_rect": [
                                        50,
                                        430,
                                        35.0,
                                        22.0
                                    ],
                                    "text": "out 1"
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-10",
                                    "maxclass": "newobj",
                                    "numinlets": 1,
                                    "numoutlets": 0,
                                    "patching_rect": [
                                        170,
                                        430,
                                        35.0,
                                        22.0
                                    ],
                                    "text": "out 2"
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-11",
                                    "maxclass": "newobj",
                                    "numinlets": 1,
                                    "numoutlets": 0,
                                    "patching_rect": [
                                        290,
                                        430,
                                        35.0,
                                        22.0
                                    ],
                                    "text": "out 3"
                                }
                            },
                            {
                                "box": {
                                    "id": "obj-12",
                                    "maxclass": "newobj",
                                    "numinlets": 1,
                                    "numoutlets": 0,
                                    "patching_rect": [
                                        410,
                                        430,
                                        35.0,
                                        22.0
                                    ],
                                    "text": "out 4"
                                }
                            }
                        ],
                        "lines": [
                            {
                                "patchline": {
                                    "source": [
                                        "obj-1",
                                        0
                                    ],
                                    "destination": [
                                        "obj-8",
                                        0
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-2",
                                        0
                                    ],
                                    "destination": [
                                        "obj-8",
                                        1
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-3",
                                        0
                                    ],
                                    "destination": [
                                        "obj-8",
                                        2
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-4",
                                        0
                                    ],
                                    "destination": [
                                        "obj-8",
                                        3
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-5",
                                        0
                                    ],
                                    "destination": [
                                        "obj-8",
                                        4
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-6",
                                        0
                                    ],
                                    "destination": [
                                        "obj-8",
                                        5
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-7",
                                        0
                                    ],
                                    "destination": [
                                        "obj-8",
                                        6
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-13",
                                        0
                                    ],
                                    "destination": [
                                        "obj-8",
                                        7
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-14",
                                        0
                                    ],
                                    "destination": [
                                        "obj-8",
                                        8
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-8",
                                        0
                                    ],
                                    "destination": [
                                        "obj-9",
                                        0
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-8",
                                        1
                                    ],
                                    "destination": [
                                        "obj-10",
                                        0
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-8",
                                        2
                                    ],
                                    "destination": [
                                        "obj-11",
                                        0
                                    ]
                                }
                            },
                            {
                                "patchline": {
                                    "source": [
                                        "obj-8",
                                        3
                                    ],
                                    "destination": [
                                        "obj-12",
                                        0
                                    ]
                                }
                            }
                        ]
                    },
                    "patching_rect": [
                        30,
                        140,
                        620.0,
                        22.0
                    ],
                    "text": "gen~"
                }
            },
            {
                "box": {
                    "id": "obj-8",
                    "maxclass": "newobj",
                    "numinlets": 2,
                    "numoutlets": 0,
                    "patching_rect": [
                        30,
                        200,
                        57,
                        23.0
                    ],
                    "text": "fftout~ 1"
                }
            },
            {
                "box": {
                    "id": "obj-9",
                    "maxclass": "newobj",
                    "numinlets": 2,
                    "numoutlets": 0,
                    "patching_rect": [
                        250,
                        200,
                        57,
                        23.0
                    ],
                    "text": "fftout~ 2"
                }
            },
            {
                "box": {
                    "id": "obj-10",
                    "maxclass": "comment",
                    "numinlets": 1,
                    "numoutlets": 0,
                    "patching_rect": [
                        30,
                        260,
                        620,
                        80
                    ],
                    "text": "Engine of smoothSpace (pfft~ 2048 4 0 1, full spectrum, Hann in and out): inlet 1 / 2 = main left / right, inlet 3 / 4 = sidechain left / right. gen~ (gen/fft_engine.genexpr, generated into this file by tools/amxd.py pack) gets re / im of all four per bin and the bin index, analyses the mean of the left and right power, applies one real gain per bin to left and right and writes reference and cuts into ---fftdisp. Params from ---param (the output gain belongs to the outer gen~), buffer names from ---engine."
                }
            }
        ],
        "lines": [
            {
                "patchline": {
                    "source": [
                        "obj-1",
                        0
                    ],
                    "destination": [
                        "obj-7",
                        0
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-1",
                        1
                    ],
                    "destination": [
                        "obj-7",
                        1
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-2",
                        0
                    ],
                    "destination": [
                        "obj-7",
                        2
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-2",
                        1
                    ],
                    "destination": [
                        "obj-7",
                        3
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-3",
                        0
                    ],
                    "destination": [
                        "obj-7",
                        4
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-3",
                        1
                    ],
                    "destination": [
                        "obj-7",
                        5
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-11",
                        0
                    ],
                    "destination": [
                        "obj-7",
                        6
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-11",
                        1
                    ],
                    "destination": [
                        "obj-7",
                        7
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-1",
                        2
                    ],
                    "destination": [
                        "obj-7",
                        8
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-4",
                        0
                    ],
                    "destination": [
                        "obj-7",
                        0
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-5",
                        0
                    ],
                    "destination": [
                        "obj-6",
                        0
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-6",
                        1
                    ],
                    "destination": [
                        "obj-7",
                        0
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-7",
                        0
                    ],
                    "destination": [
                        "obj-8",
                        0
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-7",
                        1
                    ],
                    "destination": [
                        "obj-8",
                        1
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-7",
                        2
                    ],
                    "destination": [
                        "obj-9",
                        0
                    ]
                }
            },
            {
                "patchline": {
                    "source": [
                        "obj-7",
                        3
                    ],
                    "destination": [
                        "obj-9",
                        1
                    ]
                }
            }
        ]
    }
}
