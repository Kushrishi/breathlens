# Learning when to answer, instead of fitting a range afterwards

**Written on 28 December 2026 and pushed before the check was run.** Development data
only (WESAD, PPG-DaLiA). Nothing here changes the package, the shipped range or any
published result. EmoWear and WEEE stay unopened.

## Is this allowed after the last stop?

[PROTOCOL_CHEST_MOTION.md](PROTOCOL_CHEST_MOTION.md) ended with "no third chest design on
these data", and said a new range method would be a new question with its own plan. This
is that question. The two estimates (D1, D2) are unchanged. Only the decision to answer is
new. It is still another look at the same 30 people, so a pass here is weak evidence and
earns only a fresh-test plan.

## Why it could work where the range failed

The range asked "how wide must the interval be to hold 90% of errors in this window?" That
needs the size of rare large errors, and six calibration people could not give it. The use
in mind needs less: **is this estimate within ±4.5 breaths/min, yes or no?** That is one
yes-or-no label per window, learned from every window, with one threshold. The width never
changes, so one hard person cannot stretch it.

## Method, one version

* **Label:** the estimate is within 4.5 breaths/min of the reference.
* **Selector:** gradient-boosted trees (the settings of `range_v3.PARAMS`) on the inputs
  the range used: signal features, the three pulse estimates, the estimate itself and four movement
  inputs. Each person has equal weight.
* **Threshold:** on the source dataset, each person is scored by a selector that never saw
  them (five person folds). The threshold is the lowest score at which the answered windows
  are right 90% of the time, people weighted equally, and stay so at every higher threshold
  that still answers 5% of windows. If there is none, it never answers.
* The final selector is fitted on all source people and applied to the other dataset.

D1 (chest, no training) and D2 (pulse and chest, trained as before) are tried. D0, the
pulse alone, is reported only.

## Pass mark

Build on one dataset, score on the other, both ways. A design passes only if, in both
directions:

1. at least 40% of windows are answered;
2. at least 85% of answers are within ±4.5;
3. at least 80% are, in every movement level that gets answers;
4. **no hidden danger:** of all windows where the true rate is 11 or less, or 21 or more, at most
   10% get a wrong answer;
5. **better than guessing:** on the same answered windows, more answers are right than when
   the source dataset's average rate is always given (95% person-bootstrap interval of the
   difference above zero).

Marks 1 to 3 are those the range had to meet. Marks 4 and 5 are new and stricter,
because most resting people breathe 12 to 20 times a minute and a constant guess with
±4.5 is often right.

## What happens next, decided now

* **D1 passes:** D1 is the candidate, even if D2 also passes. **Only D2:** D2 is.
* **A candidate exists:** a fresh-test plan is written. Opening EmoWear is a decision of its
  own.
* **Neither passes:** stop. No second selector, threshold or width on these data.

## Limits known now

15 healthy people per dataset. The belt and the chest accelerometer share one unit. The
90% is a target set on 15 people, not a guarantee.
