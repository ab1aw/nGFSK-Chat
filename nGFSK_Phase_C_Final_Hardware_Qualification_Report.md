# NGFSK-WS-C-002 — Final Phase C hardware qualification report
Revision 1.0 | 2026-12-12 | Engineering closure complete; final owner acceptance pending

## 1. Scope and evidence
Freeze 02, nGFSK-Chat 0.2.0, receiver build `phase-b-closure-02`, E1-UTF8 unchanged. Qualified physical direction: COM24 TX to COM5 RX only, QDX-M firmware 1_10, nominal 474000 Hz, existing authorized bench arrangement. The owner confirmed C-01 preparation, fully validated C-02 receive-only verification and confirmed C-05 resource and safety observations. Reverse physical direction is unsupported by the hardware arrangement and is not applicable; virtual bidirectional evidence remains software-only. No new transmissions or DSP changes were made during closure.

This revision supersedes the pending-evidence disposition in the preserved forward report Rev 0.1. That report remains the detailed measurement and replay method record. The current closure checked archive CRCs, prior manifests, all candidate member hashes against both Phase B archives, and independently reconciled the physical raw DATA bytes and exact accepted frame identities/sample positions against the saved candidate replay. The original-receiver results are preserved prior execution evidence, not newly executed tests. See `closure_audit.json` and the forward evidence archive.

## 2. Experiment results
| Test | Observable frames | Original exact | Freeze 02 exact | RX bytes | WAV RMS dBFS | Frame RMS range dBFS |
|---|---:|---:|---:|---:|---:|---|
| C03-01 | 24 | 24 | 24 | 60 | -46.41 | -48.25 to -43.57 |
| C03-03 | 21 | 21 | 21 | 49 | -47.73 | -48.09 to -47.40 |
| C03-05 | 17 | 17 | 17 | 39 | -46.95 | -47.39 to -46.76 |
| C04-01 | 24 | 8 | 24 | 60 | -49.32 | -51.37 to -45.54 |
| C04-02 | 24 | 0 | 24 | 60 | -50.50 | -50.98 to -50.13 |
| C04-03 | 24 | 0 | 24 | 60 | -54.17 | -56.29 to -52.32 |
| C04-04 | 24 | 0 | 24 | 60 | -55.25 | -55.36 to -54.70 |
| C05-01 | 54 | 54 | 54 | 150 | -38.16 | -38.50 to -38.03 |
| C05-02 | 51 | 51 | 51 | 141 | -43.22 | -43.89 to -41.86 |
| C05-03 | 64 | 5 | 64 | 180 | -52.04 | -60.11 to -42.47 |
| C05-04 | 64 | 26 | 64 | 180 | -37.46 | -59.72 to -33.09 |

Nine complete messages exact; two intentional late entries exact suffixes, with 30 and 39 deliberately missed prefix bytes. 347 DATA, 33 IDLE, 11 EOT; 1039 independently TX-corroborated bytes. Candidate 391/391 observable frames, original 206/391 (52.69%); weak cases 8/96 vs 96/96; variable antenna 31/128 vs 128/128. No incorrect or spurious candidate acceptance observed. Original 14762 rejection records are repeated evaluations, not lost frames; candidate zero. Lowest successful frame RMS -60.11 dBFS. WAV RMS differs from monitor estimates; original report preserves both. No physical predictive marker-loss recovery was evidenced. All four captures report no clipping or overflow; 11 application-reported PTT release verifications. Operator confirms responsiveness, physical PTT, disconnect and exit normal.

## 3. Stage disposition
| Stage | Disposition | Basis |
|---|---|---|
| C-01 | Satisfactory, operator confirmed | Preparation, installation/dependencies/simulation confirmed collectively; exact target version outputs not independently supplied |
| C-02 | Satisfactory, operator validated | Configuration and receive-only preflight confirmed; diagnostic records corroborate build, firmware, dial, RX and disconnect |
| C-03 | 3/3 applicable tests passed | ASCII, Unicode, repeated text and controls; C03-02/04/06 not applicable due to physical direction restriction |
| C-04 | 4/4 passed | Exact known text and controls at approximately -50/-55 dBFS |
| C-05 | Satisfactory, scoped | Two exact late-entry suffixes, two exact variable-antenna messages; qualitative operator resource and safety confirmation |

## 4. Limits and recommendation
No calibrated RF sensitivity, physical reverse-direction, hardware CFO calibration, exhaustive physical reliability, or quantitative target CPU/RSS qualification is established. Antenna changes are not calibrated fading. Existing Phase B accepted residuals A-05/A-06/A-09/A-10/A-11 remain. Nominal and weak physical evidence is favorable; no observed incorrect acceptance or safety failure blocks closure. Recommend final owner acceptance of Freeze 02 for the supported configuration, without further experiments. This report is an engineering recommendation, not owner final acceptance or blanket RF operating authorization.
