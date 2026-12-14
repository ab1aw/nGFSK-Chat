# Final deficiency traceability — Freeze 02 / Phase C closure
The original 23-finding register and all detailed requirement mappings remain in the governing specification and preserved Phase A/B packages. Final engineering disposition below supplements rather than replaces them. Implemented does not mean universally qualified.

| ID | Final disposition / evidence | Residual or deferred scope |
|---|---|---|
| WS-01 | Absolute amplitude gate removed; A-02 scaling and replay pass | PCM16 floor and RF hardware distinct |
| WS-02 | Complex waveform detection; A-03 measured gain | Physical forward replay favorable; calibrated RF gain unmeasured |
| WS-03 | Predictive tracking; A-08 designated tests pass | Arbitrary long no-information intervals not recoverable |
| WS-04 | Full-symbol projection; matched gains | General impairment model limits |
| WS-05 | Gaussian context max-log; matched detector experiment | No universal channel likelihood guarantee |
| WS-06 | Residual-adaptive soft metrics and fit guards | Fully calibrated likelihoods/damage weighting not established |
| WS-07 | Freeze 02 separates laboratory model and operational invalid state; A-10 | Operational general SNR/SINR not provided; owner accepted restriction |
| WS-08 | CFO/timing/clock tracking, 432/432 grid | Target forward operation confirmed; independent physical calibration unmeasured |
| WS-09 | Bounded persistent line/chirp mitigation; A-09 designated cases | Strong/arbitrary QRM not guaranteed |
| WS-10 | Existing exhaustive RS decoder, independent confidence improved | Bounded CRC list decoder not implemented; no proven need after measured gain |
| WS-11 | Independent fit guards, two original integrity vectors corrected | Broader rare wrong-frame/control bounds A-05 owner-accepted residual |
| WS-12 | Incremental candidate accounting; 382 historical repeat records to zero in replays | Rejections remain distinct from transmitted frame erasures; Phase C original 14762 rejection records vs candidate zero; broader field behavior unqualified |
| WS-13 | Original interleaving preserved | Protocol change trade study deferred |
| WS-14 | Existing RS retained; deterministic FEC tests | Stronger on-air code deferred |
| WS-15 | No ARQ change | Guaranteed delivery not supported; protocol trade study deferred |
| WS-16 | Bounded impulse limiter and QRN/QRN-QRM tests | Limiter at 8k before channel filter, not before 48k resampler; no full damage mask |
| WS-17 | Low-diversity/marker confidence checks; legal NUL preserved; zero observed negative false frames | A-06 statistical deferral; no zero-event guarantee |
| WS-18 | Loss-aware UTF-8 and explicit incomplete/discarded bytes; deterministic pass | No transmitter character-packing change; erasures still possible |
| WS-19 | Waveform-aware nonorthogonal tone detector | Tone spacing/alternate waveform deferred |
| WS-20 | Selected filter/blocker and PCM tests | Exhaustive alias and RF front-end response not qualified |
| WS-21 | Digital amplitude invariance over approved range | Physical RF sensitivity not established |
| WS-22 | Coordinated bounded adaptation/holdover, combined stress | Full independent tentative/degraded classification and calibrated adaptive policies not exhaustive |
| WS-23 | Cropped/context-aware marker and waveform templates | General context/edge calibration beyond designated tests limited |

Receiver/source change list and full Freeze 01→02 patch in `evidence/closure/`. Refer to acceptance record A-01–A-12 for formal measured status and explicit exceptions. No protocol change was authorized or performed. Any future trade study requires separate decision before implementation.

## Phase C reconciliation
WS-01/21: 96/96 weak-level reference frames vs 8/96 original; lowest successful frame -60.11 dBFS. WS-03/08/23: exact late-entry suffixes; no physical predictive marker-loss evidence. WS-11/17/18: 1039 TX-corroborated bytes, no observed incorrect/spurious candidate acceptance, Unicode exact; accepted statistical limitations remain. WS-12: zero candidate rejection records on these captures, not a universal claim. WS-02/04/05/06/09/16/19/22: favorable variable-antenna recovery, no independent isolation of mechanism or calibrated QRN/QRM channel. WS-07/10/13/14/15/20: prior restrictions/deferred scope unchanged. Physical reverse direction not applicable; virtual bidirectional evidence retained. All 23 findings accounted for, not all eliminated.
