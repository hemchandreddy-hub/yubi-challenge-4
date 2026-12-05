"""Precision, recall, and verdict-accuracy evaluation helpers by split, rule, and language."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from src.datagen.generator import GeneratedCall
from src.models.verdict import AuditVerdict


@dataclass(frozen=True)
class MetricsBucket:
    """TP/FP/FN counts and derived precision/recall."""

    tp: int
    fp: int
    fn: int

    @property
    def precision(self) -> float | None:
        denom = self.tp + self.fp
        return self.tp / denom if denom > 0 else None

    @property
    def recall(self) -> float | None:
        denom = self.tp + self.fn
        return self.tp / denom if denom > 0 else None


@dataclass(frozen=True)
class SplitEvaluation:
    """Evaluation summary for one dataset split ('train' or 'holdout')."""

    split: str
    total_calls: int
    exact_verdict_matches: int
    per_rule: dict[str, MetricsBucket]
    per_language_rules: dict[str, MetricsBucket]
    per_language_verdict_acc: dict[str, tuple[int, int]]

    @property
    def verdict_accuracy(self) -> float:
        return self.exact_verdict_matches / self.total_calls if self.total_calls else 0.0


def evaluate_predictions(
    items: Sequence[GeneratedCall],
    verdicts: Sequence[AuditVerdict],
) -> dict[str, SplitEvaluation]:
    """Evaluate predictions against synthetic ground truth grouped by split."""
    if len(items) != len(verdicts):
        raise ValueError("items and verdicts must have identical length")

    by_split: dict[str, list[tuple[GeneratedCall, AuditVerdict]]] = defaultdict(list)
    for item, verdict in zip(items, verdicts):
        by_split[item.split].append((item, verdict))

    results: dict[str, SplitEvaluation] = {}
    for split, pairs in sorted(by_split.items()):
        rule_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
        lang_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
        lang_verdict: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        exact = 0

        for item, verdict in pairs:
            expected_rules = set(item.expected_rules)
            actual_rules = {v.rule_id for v in verdict.violations}
            lang = item.primary_language

            lang_verdict[lang][1] += 1
            if verdict.verdict == item.expected_verdict and actual_rules == expected_rules:
                exact += 1
                lang_verdict[lang][0] += 1

            for rule_id in expected_rules | actual_rules:
                if rule_id in actual_rules and rule_id in expected_rules:
                    rule_counts[rule_id][0] += 1
                    lang_counts[lang][0] += 1
                elif rule_id in actual_rules:
                    rule_counts[rule_id][1] += 1
                    lang_counts[lang][1] += 1
                else:
                    rule_counts[rule_id][2] += 1
                    lang_counts[lang][2] += 1

        results[split] = SplitEvaluation(
            split=split,
            total_calls=len(pairs),
            exact_verdict_matches=exact,
            per_rule={
                r: MetricsBucket(*vals) for r, vals in sorted(rule_counts.items())
            },
            per_language_rules={
                l: MetricsBucket(*vals) for l, vals in sorted(lang_counts.items())
            },
            per_language_verdict_acc={
                l: (vals[0], vals[1]) for l, vals in sorted(lang_verdict.items())
            },
        )
    return results


def _fmt_pct(val: float | None) -> str:
    return "N/A" if val is None else f"{val:.3f}"


def format_evaluation_report(reports: dict[str, SplitEvaluation]) -> str:
    """Format human-readable per-rule and per-language metrics per split."""
    lines: list[str] = []
    for split, rep in reports.items():
        lines.append(
            f"=== Split: {split} ({rep.exact_verdict_matches}/{rep.total_calls} "
            f"exact={rep.verdict_accuracy:.3f}) ==="
        )
        lines.append("  Per-rule:")
        for rule_id, m in rep.per_rule.items():
            lines.append(
                f"    {rule_id}: P={_fmt_pct(m.precision)} R={_fmt_pct(m.recall)} "
                f"(tp={m.tp}, fp={m.fp}, fn={m.fn})"
            )
        lines.append("  Per-language:")
        for lang, m in rep.per_language_rules.items():
            ok, tot = rep.per_language_verdict_acc[lang]
            acc = ok / tot if tot else 0.0
            lines.append(
                f"    {lang:8s}: P={_fmt_pct(m.precision)} R={_fmt_pct(m.recall)} "
                f"verdict_acc={acc:.3f} ({ok}/{tot}, tp={m.tp}, fp={m.fp}, fn={m.fn})"
            )
    return "\n".join(lines)
