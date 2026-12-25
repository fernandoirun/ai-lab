"""A first honest score on a table: a dummy model against gradient boosting.

    uv run python baseline.py train.csv --target price [--test test.csv --id id]

Needs scikit-learn and pandas. Prints both cross-validated scores, so the number
you report always comes with the number a model that learned nothing would get.
"""
import argparse

import pandas as pd
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_score


def prepare(frame: pd.DataFrame, categories: dict | None = None) -> tuple[pd.DataFrame, dict]:
    """Text columns become category codes (the same codes for train and test)."""
    frame, categories = frame.copy(), dict(categories or {})
    for column in frame.columns:
        if frame[column].dtype == object or str(frame[column].dtype) in ("category", "string", "str"):
            if column not in categories:
                categories[column] = pd.Categorical(frame[column]).categories
            frame[column] = pd.Categorical(frame[column], categories=categories[column]).codes
            frame[column] = frame[column].where(frame[column] >= 0)     # unseen or missing -> NaN
    return frame, categories


def is_classification(target: pd.Series) -> bool:
    return target.dtype == object or target.dtype == bool or target.nunique() <= 20


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("train")
    parser.add_argument("--target", required=True)
    parser.add_argument("--test")
    parser.add_argument("--id", help="id column: left out of the features, copied to the submission")
    parser.add_argument("--folds", type=int, default=5)
    args = parser.parse_args()

    train = pd.read_csv(args.train)
    train = train[train[args.target].notna()]
    dropped = [c for c in (args.target, args.id) if c]
    test = pd.read_csv(args.test) if args.test else None
    if test is not None:
        absent = [c for c in train.columns if c not in test.columns and c not in dropped]
        if absent:      # the model cannot use what the test set lacks, and such a column is often the answer in disguise
            print("left out, because the test file does not have them: " + ", ".join(absent))
            dropped += absent
    features, categories = prepare(train.drop(columns=dropped))
    target = train[args.target]

    constant = [c for c in features if features[c].nunique(dropna=False) <= 1]
    print(f"{len(train)} rows, {features.shape[1]} features")
    print("missing values: " + (", ".join(f"{c} {v:.0%}" for c, v in features.isna().mean().items() if v) or "none"))
    if constant:
        print("columns with a single value (useless): " + ", ".join(constant))

    if is_classification(target):
        metric = "accuracy" if target.value_counts(normalize=True).max() < 0.7 else "balanced_accuracy"
        folds = StratifiedKFold(args.folds, shuffle=True, random_state=0)
        dummy, model = DummyClassifier(strategy="most_frequent"), HistGradientBoostingClassifier(random_state=0)
    else:
        metric = "neg_root_mean_squared_error"
        folds = KFold(args.folds, shuffle=True, random_state=0)
        dummy, model = DummyRegressor(strategy="mean"), HistGradientBoostingRegressor(random_state=0)

    for name, estimator in (("knows nothing", dummy), ("gradient boosting", model)):
        scores = cross_val_score(estimator, features, target, cv=folds, scoring=metric)
        print(f"{name:<18} {metric} = {scores.mean():.4f} (+/- {scores.std():.4f} over {args.folds} folds)")

    if test is not None:
        test_features, _ = prepare(test.drop(columns=[c for c in dropped if c in test.columns]), categories)
        model.fit(features, target)
        output = pd.DataFrame({args.target: model.predict(test_features[features.columns])})
        if args.id and args.id in test.columns:
            output.insert(0, args.id, test[args.id])
        output.to_csv("submission.csv", index=False)
        print(f"wrote submission.csv ({len(output)} rows). Check its format against the rules before uploading.")


if __name__ == "__main__":
    main()
