---
name: build-baseline
description: Get a first honest score on a prediction challenge with tabular data. Use when the event gives a CSV or dataset with a target to predict, a leaderboard or a metric to maximise, or the user says "Kaggle", "predict", "classification", "regression", "forecast", "train a model", "submission file".
---

# A baseline in fifteen minutes

On a data challenge the first submission matters more than the best model: it proves
the whole path from file to leaderboard works, and it gives a number to beat.

## 1. Read the task, not the data

Before opening the CSV, find out: the metric, the exact format of the submission,
how many submissions are allowed, and whether the test set comes from a later time
than the training set. Write it in `BRIEF.md`.

## 2. Run the baseline script

This skill ships `baseline.py` next to this file. Copy it into the project and run:

```
uv add scikit-learn pandas
uv run python baseline.py train.csv --target <column> [--test test.csv --id <id column>]
```

It works out whether the task is classification or regression, compares a model
that always answers the same thing against gradient boosting with cross-validation,
and writes `submission.csv` when a test file is given. Both numbers are printed.

## 3. Look for leakage before celebrating

A score that looks too good usually is. Check:

- a column that is the target under another name, or is only known after the outcome
- an id or a row order that correlates with the target
- the same entity (customer, patient, machine) in both train and validation: split
  by group, not by row
- time: if the test set is the future, validate on the last part of the training set

## 4. Improve in small measured steps

One change at a time, each with its cross-validation score written down:

1. fix the data types and the missing values the script reported
2. add the two or three features a person in the field would compute
3. tune only at the end, and only a little

Keep a table in the README: change, score before, score after. The jury wants to
see that you know why the model works, more than a third decimal.

## 5. Say what the model is for

In the pitch, translate the metric into the user's terms: how many cases it gets
right out of 100, what a mistake costs, and who checks the uncertain ones.
