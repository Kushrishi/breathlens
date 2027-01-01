# Phone self-test: protocol

Written on 2026-12-15, before any session below was recorded. It tests the phone
camera page ([kushrishi.com/breathe](https://kushrishi.com/breathe)) on a real
phone and a real finger, where until now it was only tested on simulated camera
signals ([camera.md](camera.md)).

## Question

On one person and one phone, breathing with the page's breathing guide, how close
is the reading to the guided rate, and how often does the 90% range contain it?

The guide sets the true rate, so no second device is needed. Guided breathing is
more regular than normal breathing, so this is an easier case than everyday use.
The result is stated that way.

## What you need

* The phone you will use every time (the first tests were on a Galaxy S26 Ultra).
  Do not switch phones partway through.
* A quiet place to sit, with your hand resting on a table.
* About 3 hours in total, spread over at least 4 days: 80 minutes of recording,
  plus the one-minute settling and two-minute rests.

*Corrected on 2026-12-28, before any session was recorded: the time needed was
given as about 45 minutes in total. The sessions, rates and pass marks are
unchanged.*

## Steps for each session

1. Sit for one minute first, breathing normally. Do not do a session straight
   after exercise, coffee or a meal.
2. Open kushrishi.com/breathe. Under **Breathing guide**, pick the rate the
   schedule below gives for this session.
3. Rest your hand on the table and place your fingertip lightly over the back
   camera and light. Do not press hard. Keep the hand still.
4. Press **Start**. Breathe in and out with the guide circle.
5. **Reference count.** Start a stopwatch (or a separate metronome app set to
   the same rate) when the guide starts. During the second minute, count the
   breaths you complete in exactly 60 seconds. Write the count down with the
   session number. If it differs from the guide rate by more than 1, the session
   is excluded (decided now), because you did not follow the guide.
6. After **2 minutes** (the reading needs about a minute to settle), press
   **Stop**. The page saves the check by itself. Do not press Stop early.
7. If your finger feels hot, lift it and stop. That session does not count.
   Rest at least 2 minutes between sessions.

Do no more than 10 sessions in one day.

## Schedule: 40 sessions

10 sessions at each guide rate: 6, 10, 15 and 20 breaths per minute. Each day, go
through the rates in a different order, for example:

| Day | Order of rates (repeat the order until you have done 10 sessions) |
| --- | --- |
| 1 | 10, 20, 6, 15 |
| 2 | 15, 6, 20, 10 |
| 3 | 20, 10, 15, 6 |
| 4 | 6, 15, 10, 20 |

Why 40: with 40 sessions, a range that truly holds 85% of the time shows a
measured share within about ±11 percentage points. Fewer sessions would not tell
"works" from "falls short".

## When you are done

On the page, under your checks, press **Download my checks**. Send that file in
the project, with your list of session counts (a photo of the paper is fine). Nothing is uploaded by the page itself.

The file holds the time of each session, the guided rate, the reading, the range
and your phone's browser name. Only summary numbers are published
(`benchmark/camera/self_test.py` writes no times or device text). The raw file
stays out of the repository unless you decide otherwise.

## Pre-set results (decided now)

Scored with `python benchmark/camera/self_test.py checks.json --out summary.json
--exclude N ...` (the excluded session numbers):

1. **Range:** the 90% range contains the guided rate in at least 80% of sessions.
   80%, not 90%, because on simulated camera signals the range held 84%
   ([camera.md](camera.md)); this checks that a real phone is not worse.
2. **Error:** the median absolute error over sessions is at most 2 breaths per
   minute.
3. At least 40 included sessions; with fewer, the result is reported as
   incomplete. Excluded sessions are counted and reported.

The per-rate numbers are reported too. 6 and 20 breaths per minute are the
hardest. Whatever the result, it is reported on the camera page's evidence and in
the trust report, and the range is not refitted on these sessions.

## What this will not show

* Normal, unguided breathing.
* Other people, other phones, children, or anyone moving.
* Clinical accuracy. One person on one phone is a check, not a study.

## Note, 1 January 2027

The public page no longer offers the live camera reading. No session of this test has been recorded. If it is ever run, it needs the live code switched back on in a local copy (`LIVE_PAUSED = false` in `web/camera/app.js`); the protocol above is unchanged.
