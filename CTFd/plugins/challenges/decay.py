from __future__ import division  # Use floating point for math calculations

import math

from flask import g, has_request_context

from CTFd.models import Solves
from CTFd.utils.modes import get_model


def get_solve_count(challenge):
    Model = get_model()

    if has_request_context() and getattr(g, "kn1ghts_atomic_attempt", False):
        eligible = Model.query.with_entities(Model.id).filter_by(
            hidden=False, banned=False
        )
        # Lock solve rows for a current read without taking locks on other teams.
        return (
            Solves.query.with_entities(Solves.id)
            .filter(
                Solves.challenge_id == challenge.id, Solves.account_id.in_(eligible)
            )
            .with_for_update(read=True)
            .count()
        )

    solve_count = (
        Solves.query.join(Model, Solves.account_id == Model.id)
        .filter(
            Solves.challenge_id == challenge.id,
            Model.hidden == False,
            Model.banned == False,
        )
        .count()
    )
    return solve_count


def linear(challenge, solve_count=None):
    if solve_count is None:
        solve_count = get_solve_count(challenge)

    # If the solve count is 0 we shouldn't manipulate the solve count to
    # let the math update back to normal
    if solve_count != 0:
        # We subtract -1 to allow the first solver to get max point value
        solve_count -= 1

    value = challenge.initial - (challenge.decay * solve_count)

    value = math.ceil(value)

    if value < challenge.minimum:
        value = challenge.minimum

    return value


def logarithmic(challenge, solve_count=None):
    if solve_count is None:
        solve_count = get_solve_count(challenge)
        if challenge.decay == 0:
            challenge.decay = 1

    # If the solve count is 0 we shouldn't manipulate the solve count to
    # let the math update back to normal
    if solve_count != 0:
        # We subtract -1 to allow the first solver to get max point value
        solve_count -= 1

    # Handle situations where admins have entered a 0 decay
    # This is invalid as it can cause a division by zero
    decay = 1 if challenge.decay == 0 else challenge.decay

    # It is important that this calculation takes into account floats.
    # Hence this file uses from __future__ import division
    value = (
        ((challenge.minimum - challenge.initial) / (decay**2)) * (solve_count**2)
    ) + challenge.initial

    value = math.ceil(value)

    if value < challenge.minimum:
        value = challenge.minimum

    return value


DECAY_FUNCTIONS = {
    "linear": linear,
    "logarithmic": logarithmic,
}
