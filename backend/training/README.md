# Model card: the cred-ible score

Everyone starts at 300. Five habits, read from six months of a bank statement, earn the other 600 points.
This is the whole model:

| Habit | Earns nothing | Earns everything | Points |
|---|---|---|---|
| Never runs out of money | a bounced payment or low-balance charge in any month | none in six months | **170** |
| Comfortable days | half a month's income in the account on half of the days or fewer | every day | **140** |
| Lowest balance | empty | a month's income | **110** |
| Steady income | swings by its own size | the same every month | **100** |
| Regular payments | nobody is paid monthly | a tenth of income goes to rent, bills or instalments | **80** |

Between the two ends the points follow a straight line, so a better habit never costs points and the reasons
shown to a borrower always add up to the score.

## What it learned from

681 loans from a Czech bank, granted from 1993 to 1998, with every transaction before each loan. Payments were
missed on 75 of them. The data was released for the [PKDD'99 Discovery Challenge](https://sorry.vse.cz/~berka/challenge/pkdd1999/berka.htm)
and holds no names. It is the only public data I found with both full bank statements and loan outcomes.
One of the 682 loans is left out because its account has too little history to measure.

The signals are measured by [`app/cash_flow.py`](../app/cash_flow.py), the same function that reads an uploaded
statement. Amounts are compared with the person's own income, so crowns and rupees mean the same thing.

## How well it works

Every number is from loans the scorecard had not seen. AUC is the chance that someone who paid scores higher
than someone who missed payments: 0.5 is a coin toss, 1 is perfect.

| Test | AUC |
|---|---|
| **This scorecard** | **0.88** (95% range 0.84 to 0.92) |
| Boosted trees on the same signals, a black box | 0.88 |
| Lowest balance alone | 0.82 |
| Income alone | 0.54 |
| Learned from older loans, tested on 273 newer ones | 0.92 (0.85 to 0.98) |
| Outcomes shuffled, which should teach it nothing | 0.52 |

| Score | People | Missed payments | Predicted |
|---|---|---|---|
| 800 to 900 | 269 | 0.7% | 0.9% |
| 650 to 799 | 299 | 8.7% | 7.7% |
| 300 to 649 | 113 | 41.6% | 43.8% |

**Shorter statements are worse, and look better.** With three months instead of six the AUC falls to 0.82 and
scores come out 41 points too high on average, because there was less time to see trouble. With two months it is
0.69. The app lowers its confidence and asks for a longer statement.

**Parking money does not help.** Adding two months' income to the account for its last week lowers the score by
23 points on average, though a few people gain (61 points at most).

**Loan size matters too.** Payments of up to 20% of income were missed on 7.5% of loans, larger ones on 23.2%.
That is where the app's loan limit comes from.

## Is it fair?

Sex and age are never inputs. The scores still have to be checked for them:

| Group | People | Average score | AUC | Paid, but scored under 650 |
|---|---|---|---|---|
| Women | 347 | 751 | 0.89 | 9.8% |
| Men | 334 | 751 | 0.88 | 12.0% |
| Under 30 | 208 | 750 | 0.86 | 11.9% |
| 30 to 49 | 316 | 752 | 0.87 | 11.0% |
| 50 and over | 157 | 751 | 0.94 | 9.3% |

These differences are within what chance gives in groups of this size. Caste, religion and region cannot be
checked here, because the data has nothing on them.

## The trap in this data

After a loan starts, the answer is written in the account. All 76 borrowers who missed payments went below zero
at some point, and none of the other 606 did. A model that is given those later transactions looks perfect and is
useless. Here nothing from the day of the loan or after it reaches the model.

## Do not use it to decide on real loans

- **It is old and foreign.** Czech accounts in the 1990s had no UPI. The order from worst to best may carry over:
  studies of US lenders found balances, volatility and shortfalls predictive as well
  ([FinRegLab](https://finreglab.org/?p=2045), [NBER](https://www.nber.org/system/files/working_papers/w33367/revisions/w33367.rev1.pdf)).
  The exact rates are untested in India and need Indian loans to set them.
- **75 missed loans is little.** That is why there are only five signals, why points are rounded to tens, and why
  every result comes with a range. On the newer loans it expected 30 misses and 20 happened.
- **It only saw people who got a loan.** Nobody knows how those the bank turned down would have done.
- **Cash is invisible.** Someone paid and paying in cash looks poorer and less regular than they are.
- **Rent, GST and bill timing are shown but not scored,** because this data cannot say whether they predict anything.

## Run it yourself

```bash
cd backend
pip install -r requirements-dev.txt
python -m training.train       # loans.csv to app/scorecard.json
python -m training.evaluate    # every number above, to training/report.json
```

`loans.csv` holds the measured signals, so the raw data is not needed. To rebuild it, download the challenge data
and run `python -m training.berka path/to/folder`. The tests train again and fail if the shipped scorecard differs.
