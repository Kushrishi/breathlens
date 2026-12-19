"""Power of the range v4 pre-set tests (PROTOCOL_RANGE_V4.md), by number of people.

Each person either is or is not covered 80% of the time or more, so the share of such
people is binomial. Test 1: share >= 0.75. Test 2: normal 95% upper bound >= 0.80.
Run: python benchmark/learned/power/range_v4_power.py
"""
import numpy as np
rng=np.random.default_rng(20261218)
R=4000
print("people  true share  P(test 1 passes)  P(test 2 passes)")
for N in (60,100,200,500,1000):
    for p in (0.70,0.75,0.786,0.80,0.85):
        k=rng.binomial(N,p,R); sh=k/N
        t1=(sh>=0.75).mean()
        se=np.sqrt(sh*(1-sh)/N); t2=((sh+1.96*se)>=0.80).mean()
        print(N,p,round(t1,3),round(t2,3))
