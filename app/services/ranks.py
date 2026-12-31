import asyncio
import json
from pathlib import Path

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class RankItem(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    min_points: int = Field(ge=0, validation_alias=AliasChoices("min_points", "min"))
    max_points: int = Field(ge=0, validation_alias=AliasChoices("max_points", "max"))
    name: str = Field(
        min_length=1, max_length=64, validation_alias=AliasChoices("name", "title")
    )
    cashback_percent: int = Field(
        ge=0, le=100, validation_alias=AliasChoices("cashback_percent", "cashback")
    )


class RanksStore:
    def __init__(self):
        self._ranks: list[RankItem] = []

    async def load_from_file(self, path: Path):
        data = json.loads(await asyncio.to_thread(path.read_text, "utf-8"))
        if not isinstance(data, list) or not data:
            raise ValueError("Expected a non-empty list of ranks")
        ranks = [RankItem.model_validate(entry) for entry in data]
        ranks.sort(key=lambda rank: rank.min_points)
        if ranks[0].min_points != 0:
            raise ValueError("Rank ranges must start at 0")

        for index, rank in enumerate(ranks):
            is_last = index == len(ranks) - 1
            if is_last:
                if 0 < rank.max_points < rank.min_points:
                    raise ValueError("Invalid last rank range")
            else:
                if rank.max_points < rank.min_points:
                    raise ValueError(
                        "Rank max_points must be greater than or equal to min_points"
                    )
                next_rank = ranks[index + 1]
                if rank.max_points == 0 or next_rank.min_points != rank.max_points + 1:
                    raise ValueError(
                        "Rank ranges must be contiguous and non-overlapping"
                    )
        self._ranks = ranks

    async def get_rank_by_points(self, points: int) -> RankItem | None:
        return next(
            (rank for rank in reversed(self._ranks) if points >= rank.min_points), None
        )

    async def all_ranks(self):
        return list(self._ranks)
