"""Generator SDK: deterministic, bounded, team-specific file generation."""
import hashlib
import io
import json
import random
import re
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True)
class AssignmentInput:
    assignment_id: int
    team_id: int
    challenge_id: int
    revision: int
    seed: str
    flag: str


@dataclass(frozen=True)
class ArtifactOutput:
    filename: str
    content: bytes
    content_type: str = "application/octet-stream"

    def validate(self):
        path = PurePosixPath(self.filename)
        if (
            path.is_absolute()
            or len(path.parts) != 1
            or "\\" in self.filename
            or self.filename in ("", ".", "..")
            or len(self.content) > 16 * 1024 * 1024
        ):
            raise ValueError("Artifact must be a single safe filename, at most 16 MiB")
        return self


def forensic(input_data):
    """Example: decode a base64 record hidden among equally-sized log records."""
    import base64

    rng = random.Random(input_data.seed)
    entries = []
    hidden = rng.randrange(20, 80)
    for index in range(100):
        message = (
            input_data.flag
            if index == hidden
            else hashlib.sha256(f"{input_data.seed}:{index}".encode()).hexdigest()
        )
        entries.append(
            {
                "sequence": index,
                "encoding": "base64",
                "payload": base64.b64encode(message.encode()).decode(),
            }
        )
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        info = zipfile.ZipInfo("events.json", date_time=(2020, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(info, json.dumps(entries, sort_keys=True))
    return ArtifactOutput(
        "evidence.zip", stream.getvalue(), "application/zip"
    ).validate()


# Register reviewed generators here. Never execute uploaded Python or shell text.
GENERATORS = {"forensic-v1": forensic}


def emit_milestone(name):
    """Optional challenge telemetry. It remains untrusted after challenge compromise."""
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", name):
        raise ValueError(
            "Milestone names must be short identifiers, never flags or credentials"
        )
    print(
        "LOCKED_EVENT " + json.dumps({"id": str(uuid.uuid4()), "name": name}),
        flush=True,
    )
