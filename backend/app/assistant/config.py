"""Which models may be used, and how. Read from ``models.json``.

One of them is the default, and the administrator may select another. A selected model that is
missing is reported, never replaced. ``evaluated`` stays false until the comparison test has
chosen a model (FR-15.1).
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

CONFIG_FILE = Path(__file__).with_name("models.json")


class ConfigInvalid(Exception):
    pass


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ModelOptions(_Strict):
    temperature: float = Field(ge=0, le=2)
    seed: int
    num_ctx: int = Field(ge=2048, le=131072)
    num_predict: int = Field(ge=1, le=4096)
    # Required, because a model can come with its own values and ours replace them only if
    # they are sent. Punishing repeated text could change a telephone number.
    presence_penalty: float = Field(ge=-2, le=2)
    frequency_penalty: float = Field(ge=-2, le=2)
    repeat_penalty: float = Field(gt=0, le=2)
    # Read the part outside the graphics card from the file. Ollama would copy it on Windows:
    # one load of Gemma then needs 8.8 instead of 6.0 GB, and failed when Windows was short of it.
    use_mmap: bool


class ModelConfig(_Strict):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{0,39}$")
    display_name: str = Field(min_length=1, max_length=60)
    provider: Literal["ollama"]
    timeout_s: int = Field(ge=5, le=600)  # for one answer of the model
    config_version: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,19}$")
    model: str = Field(min_length=1, max_length=200)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    licence: str = Field(min_length=1)
    runtime_version: str = Field(min_length=1)
    think: bool
    options: ModelOptions
    keep_alive: str = Field(pattern=r"^[1-9][0-9]?m$")
    evaluated: bool


class Registry(_Strict):
    default: str
    models: tuple[ModelConfig, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _names(self) -> Self:
        ids = [m.id for m in self.models]
        if len(set(ids)) != len(ids) or self.default not in ids:
            raise ValueError("ids must differ and the default must be one of them")
        return self

    def get(self, model_id: str | None = None) -> ModelConfig:
        wanted = model_id or self.default
        for model in self.models:
            if model.id == wanted:
                return model
        raise ConfigInvalid("the selected model is not in the configuration")


def load_registry(path: Path = CONFIG_FILE) -> Registry:
    try:
        return Registry.model_validate_json(path.read_bytes())
    except (OSError, ValidationError) as exc:
        raise ConfigInvalid("the model configuration is missing or not valid") from exc


def load_config(path: Path = CONFIG_FILE, model_id: str | None = None) -> ModelConfig:
    return load_registry(path).get(model_id)
