from __future__ import annotations

from analysis.selectors.runs import get_run_for_user


def get_report_run(user, run_id):
    return get_run_for_user(user, run_id)
