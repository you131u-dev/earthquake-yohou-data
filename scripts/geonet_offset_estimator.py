#!/usr/bin/env python3
"""Small, testable implementation of the published GSI 25-baseline estimator.

GSI's published standard method uses the mean of each 10-day pre/post window,
then removes the two baseline estimates with the largest absolute deviation
from the component-wise median before averaging the remaining 23.
"""
from statistics import median
from datetime import timedelta


def mean_xyz(values, days):
    """Arithmetic mean for each XYZ component over all requested days.

    The standard method requires every selected day. Missing-day/long-gap
    special handling is deliberately not approximated by this helper.
    """
    result = []
    for axis in range(3):
        samples = [values[day][axis] for day in days if day in values]
        if len(samples) != len(days):
            raise ValueError(
                f"expected {len(days)} daily samples for component {axis}, "
                f"found {len(samples)}"
            )
        result.append(sum(samples) / len(samples))
    return tuple(result)



def select_event_windows(values, event_day, window=10, max_days=50, exclude_days=1):
    """Choose the nearest available 10 observations on each side within 50 days.

    The event day and the adjacent day on each side are excluded. Returns
    chronological lists, or (None, None) when either side has fewer than the
    requested number of observations.
    """
    before_candidates = [
        day for day in values
        if event_day - timedelta(days=max_days) <= day
        <= event_day - timedelta(days=exclude_days + 1)
    ]
    after_candidates = [
        day for day in values
        if event_day + timedelta(days=exclude_days + 1) <= day
        <= event_day + timedelta(days=max_days)
    ]
    before = sorted(before_candidates, reverse=True)[:window]
    after = sorted(after_candidates)[:window]
    if len(before) != window or len(after) != window:
        return None, None
    return sorted(before), after


def mean_of_23_closest_to_median(values):
    """Average 23 of 25 estimates after excluding two farthest from median."""
    if len(values) != 25:
        raise ValueError(f"expected 25 baseline estimates, got {len(values)}")
    center = median(values)
    # Stable ordering makes ties deterministic while following the published
    # rule: remove the two observations with the greatest absolute deviation.
    excluded = set(sorted(
        range(len(values)),
        key=lambda index: abs(values[index] - center),
        reverse=True,
    )[:2])
    retained = [value for index, value in enumerate(values) if index not in excluded]
    return sum(retained) / 23


def estimate_xyz_from_25_baselines(baselines):
    """Apply the published component-wise 25-to-23 reduction to XYZ vectors."""
    if len(baselines) != 25:
        raise ValueError(f"expected 25 baseline vectors, got {len(baselines)}")
    return tuple(
        mean_of_23_closest_to_median([vector[axis] for vector in baselines])
        for axis in range(3)
    )
