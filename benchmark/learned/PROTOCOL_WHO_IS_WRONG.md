# When breathing is fast, who is wrong: the answer key, the method, or the pulse?

**Written on 31 December 2026 and pushed before any signal below was read.** Only file
headers (channel names and lengths) were opened. This is a development check that chooses
a direction. It is not a confirmatory test, and it changes no package, range or paper.

## Why

BreathLens reads fast breathing (25 breaths/min or more) 11.5 to 13.2 too low in three of
four intensive-care groups. The cause is not settled. Every one of those groups, and the
largest published pulse benchmarks from this hospital, take the "true" rate from one
automatic reading of the chest-impedance signal. If that reading is wrong when breathing is fast, methods
are being marked against a faulty answer key. If it is right, either the method or the
pulse is at fault, and those need opposite responses.

Central venous pressure (CVP) moves with each breath and does not use the chest electrodes,
so it can act as a second witness. Arterial pressure is a third.

## People

All 73 intensive-care patients who (a) were **already used** in Tests 4 to 6 and (b) have
pulse, chest and CVP channels in one record: 30 from the MIMIC-IV Waveform Database 0.1.0
and 43 from the MIMIC-III Waveform Database Matched Subset 1.0, both open access (ODbL).
The 43 are among the 117 subjects that `PROTOCOL_EXT_PPG_RATE.md` already removes whole, so
no locked patient is opened. List: `benchmark/results/learned/who_is_wrong_selection.json`.

## Reading the signals

* Up to 40 ten-minute blocks per person, drawn in a fixed random order from all segments of
  ten minutes or more that hold the three channels. Windows are 60 s, side by side.
* **Chest rate:** the rule of Tests 3 to 6, unchanged (two breath counters agree within 2).
* **CVP rate and third rate:** the same two counters and the same rule on CVP, and on
  arterial pressure (pulmonary artery pressure if there is none). A CVP block whose
  median is outside -5 to 40 mmHg is dropped. Both pressures are first low-passed at 45 per
  minute, so heartbeats are not counted as breaths. (Added on 31 December after a check on made-up
  signals failed, still before any patient signal was read. The chest rule is untouched.)
* **Pulse:** the shipped network; the untrained hybrid; and three guesses, the strongest
  spectral peak from 6 to 60 breaths/min in each of the three pulse traces.
* "Agree" always means within 3 breaths/min.

## Check on the witness, first

Where the chest rate is 12 to 20, CVP must agree in at least **85%** of windows (mean over
people with 10 or more). If not, CVP is not a fit witness here: stop, and answer nothing.
At least **12 people** must have 8 or more windows with a chest rate of 25 or more and a CVP
rate. If not: "not established", and no more blocks are drawn.

## Three questions

Shares are averaged over people; 95% intervals resample people (4,000 draws).

1. **Is the answer key wrong?** Chest rate 25 or more, all three rates present, people with 5 or more such
   windows (at least 10 people). The chest is *outvoted* when CVP and the third signal agree
   with each other and both disagree with it. **Yes** if outvoted in at least 10%, lower limit
   above 5%. (Labels wrong by 10 breaths in 10% of windows add about 1 breath/min of error;
   the best published average errors are near 2.9.)
2. **Does the method read low even when the rate is confirmed?** Chest and CVP agree and
   their mean is 25 or more; people with 5 or more such windows. **Yes** if the median person's median
   network error is -5 or lower and the upper limit is below -3.
3. **Is the fast rate in the pulse?** Same windows. A hit is any of the three guesses within
   3 of the confirmed rate. **Yes** if the median person has hits in at least 70% of windows
   and beats the same guesses scored against other people's confirmed rates by at least 20
   points, lower limit above 10.

## What each answer leads to, decided now

* **1 is yes:** the direction is the answer key itself: a three-witness reference on the open
  MIMIC-III patients never used, and a re-marking of published kinds of method against it.
* **1 is no, 3 is yes:** the rate is there and the method loses it. The direction is a new
  estimator trained on witnessed labels, aimed at fast breathing.
* **1 is no, 3 is no:** no more pulse-only work on fast breathing. The finding goes in the
  paper as a limit of the three known pulse traces, not as proof that nothing could work.
* Any next step needs new patients and its own plan. Whether to use patients from the parent
  of the locked test is Kush's decision.

## Limits known now

These people shaped earlier versions of the range (not the network). CVP patients are
sicker and often ventilated. A shared disturbance, such as movement, can fool two witnesses
at once. Two breath-related pressure waves per breath would make CVP read high. Windows where
CVP gives no clear rate are missing, not wrong. Three guesses make question 3 a best case.

## Result, 31 December 2026: stopped at the witness check

**CVP was not a fit witness, so by the rule above none of the three questions is answered.**
At normal chest rates CVP agreed in 64% of windows (95% interval 58 to 71; 51 people); 85% was needed.
CVP rates borrowed from *other* people agree about 53% of the time (looked at afterwards), so CVP read
this way says little about normal breathing. It mostly read high, and gave a clear rate in only 30% of those windows.

73 people were listed; 63 gave windows (13,470), and 10 never had the three signals at once. File:
`benchmark/results/learned/who_is_wrong_summary.json`.

What the three questions would have shown, **for the record only**:

| Question | Seen | Mark |
| --- | --- | --- |
| Chest outvoted when it reads 25 or more | 2.6% (0.9 to 4.6; 28 people) | 10% |
| Network error where chest and CVP agree on a fast rate | -11.4 (-12.4 to -6.1; 35 people) | -5 |
| Fast rate found in the pulse, best of three guesses | 50% (40 to 63), against 36% by chance | 70%, and 20 points above chance |

These lean towards the chest reading being right and the known pulse traces not holding the rate.
They are not findings: the witness failed its own check, and these people were used before.

**Next:** no second witness rule on these people, because it would be tuned after seeing them. The
locked test (`PROTOCOL_EXT_PPG_RATE.md`), with its blinded hand count of the chest signal, is still
the proper way to separate a wrong reference from a wrong method.

**How it ran.** The rates came from Actions runs 53039932276 (61 people), 53052901768 (11) and
53056433873 (1). Parallel workers stalled and one machine could not connect, so people were read in
parts; the reading and scoring rules did not change after the first signal was read. Scoring ran
once, after all 73 were in.
