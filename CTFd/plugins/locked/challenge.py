import json
from types import SimpleNamespace

from flask import request

from CTFd.exceptions.challenges import (
    ChallengeCreateException,
    ChallengeUpdateException,
)
from CTFd.models import db
from CTFd.plugins.challenges import BaseChallenge, ChallengeResponse
from CTFd.utils.user import is_admin

from . import service
from .models import Assignment, LockedChallenge


class RedactedRequest:
    form = {"submission": "[redacted]"}

    def __getattr__(self, name):
        return getattr(request, name)


def redacted_request():
    return RedactedRequest()


class TeamLockedChallenge(BaseChallenge):
    id = "locked"
    name = "locked"
    challenge_model = LockedChallenge
    templates = {
        "create": "/plugins/locked/assets/create.html",
        "update": "/plugins/locked/assets/update.html",
        "view": "/plugins/locked/assets/view.html",
    }
    scripts = {
        "create": "/plugins/locked/assets/admin-challenge.js",
        "update": "/plugins/locked/assets/admin-challenge.js",
        "view": "/plugins/locked/assets/challenge.js",
    }

    @classmethod
    def create(cls, request):
        data = dict(request.get_json() or request.form)
        try:
            manifest = data.pop("manifest", {"generator": "forensic-v1"})
            manifest = service.validate_manifest(
                json.loads(manifest) if isinstance(manifest, str) else manifest
            )
        except ValueError as exc:
            raise ChallengeCreateException(str(exc))
        data.pop("revision", None)
        data["type"], data["manifest"], data["revision"] = "locked", manifest, 1
        # BaseChallenge accepts the same request-like form contract.
        return super().create(SimpleNamespace(form=data))

    @classmethod
    def update(cls, challenge, request):
        data = dict(request.get_json() or request.form)
        data.pop("revision", None)
        data.pop("publish_revision", None)
        if "manifest" in data:
            try:
                manifest = data["manifest"]
                manifest = service.validate_manifest(
                    json.loads(manifest) if isinstance(manifest, str) else manifest
                )
                data["manifest"] = manifest
            except ValueError as exc:
                raise ChallengeUpdateException(str(exc))
            if (
                manifest != challenge.manifest
                and Assignment.query.filter_by(
                    challenge_id=challenge.id, revision=challenge.revision
                ).first()
            ):
                raise ChallengeUpdateException(
                    "Assigned content is frozen; use Publish new revision"
                )
        if "type" in data and data["type"] != "locked":
            raise ChallengeUpdateException("Locked challenges cannot change type")
        return super().update(challenge, SimpleNamespace(form=data))

    @classmethod
    def read(cls, challenge):
        data = super().read(challenge)
        data["revision"] = challenge.revision
        if is_admin():
            data["manifest"] = challenge.manifest
        else:
            data["locked"] = {
                "artifact": bool(challenge.manifest.get("generator")),
                "instance": bool(challenge.manifest.get("template")),
                "protocol": challenge.manifest.get("protocol", "web"),
            }
        return data

    @classmethod
    def attempt(cls, challenge, request):
        if is_admin():
            return ChallengeResponse(
                "incorrect",
                "Use the example solution checks; admin previews issue no competition flags",
            )
        user, team = service.actor()
        service.lock_team(team.id)
        if service.restriction(team.id).until:
            # The upstream guard returns before attempt accounting. This protects direct plugin calls too.
            from flask import abort

            abort(423)
        data = request.form or request.get_json() or {}
        provided = data.get("submission", "")
        if not isinstance(provided, str) or len(provided) > 4096:
            return ChallengeResponse("incorrect", "Incorrect")
        correct = service.check_flag(team, challenge, provided.strip(), user.id)
        # Keep the team row locked until upstream records the solve/failure.
        # The response hook commits attempts on already-solved challenges.
        return ChallengeResponse(
            "correct" if correct else "incorrect", "Correct" if correct else "Incorrect"
        )

    @classmethod
    def solve(cls, user, team, challenge, request):
        from CTFd.plugins.challenges import store_submission

        super().solve(user, team, challenge, redacted_request())
        e = service.event("submission.solved", team.id, challenge.id, user.id)
        service.detect_solve(team.id, challenge.id, e)
        store_submission()

    @classmethod
    def fail(cls, user, team, challenge, request):
        super().fail(user, team, challenge, redacted_request())

    @classmethod
    def ratelimited(cls, user, team, challenge, request):
        super().ratelimited(user, team, challenge, redacted_request())

    @classmethod
    def delete(cls, challenge):
        from flask import abort

        abort(
            409,
            "Archive Locked challenges by hiding them; assignments retain ownership evidence",
        )
