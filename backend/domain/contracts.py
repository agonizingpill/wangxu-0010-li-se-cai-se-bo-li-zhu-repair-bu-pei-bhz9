"""Validate archived beads, permission ledgers and dry mock color observations."""
from datetime import date
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

Code = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9-]{2,35}$")]
Channel = Annotated[int, Field(ge=0, le=255)]
RGB = tuple[Channel, Channel, Channel]


class Medium(StrEnum):
    CLEAR = "clear-film"
    NEUTRAL = "neutral-bed"


class LockState(StrEnum):
    LOCKED = "locked"
    WITHDRAWN = "withdrawn"
    WITNESSED = "witnessed"


class Instrument(StrEnum):
    REFERENCE = "reference"
    NEW = "new"


class ObjectIn(BaseModel):
    code: Code
    object_name: str = Field(min_length=3, max_length=90)
    owner_ledger: Code
    repair_permitted: bool
    received_on: date


class SocketIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    code: Code
    mount_position: str = Field(min_length=2, max_length=75)
    bore_mm: float = Field(ge=1, le=32)
    seat_depth_mm: float = Field(ge=0.5, le=25)
    target_rgb: RGB


class BeadIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    code: Code
    archive_lot: Code
    provenance_note: str = Field(min_length=8, max_length=280)
    diameter_mm: float = Field(ge=1, le=35)
    thickness_mm: float = Field(ge=0.5, le=30)
    dry_rgb: RGB
    reflection_pct: float = Field(ge=0, le=100)
    instrument: Instrument = Instrument.REFERENCE
    calibration_batch: Code | None = None

    @model_validator(mode="after")
    def batch_only_for_new_instrument(self):
        if self.instrument == Instrument.REFERENCE and self.calibration_batch is not None:
            raise ValueError("Reference-instrument beads are compared directly without a calibration batch")
        return self


class SampleIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    code: Code
    panel: Code
    medium: Medium
    dry_rgb: RGB
    cured_rgb: RGB
    reflection_pct: float = Field(ge=0, le=100)


class MatchIn(BaseModel):
    medium: Medium


class CalibrationBatchIn(BaseModel):
    code: Code
    note: str = Field(default="", max_length=280)


class CardReadingIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    card: Code
    plate: Code
    instrument: Instrument
    rgb: RGB


class ReadingsIn(BaseModel):
    readings: list[CardReadingIn] = Field(min_length=1, max_length=64)


class BeadLockIn(BaseModel):
    bead_code: Code
    job_id: int = Field(gt=0)


class WithdrawalIn(BaseModel):
    note: str = Field(min_length=5, max_length=280)


class WitnessIn(BaseModel):
    bead_code: Code
    observed_rgb: RGB
    note: str = Field(min_length=8, max_length=280)
