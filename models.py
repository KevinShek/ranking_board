"""Ordered ranking + bench models."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RankedGame:
    igdb_id: int
    name: str
    image_id: str | None = None


@dataclass
class RankingBoard:
    title: str = "My Ranking"
    games: list[RankedGame] = field(default_factory=list)
    bench: list[RankedGame] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.games)

    def _contains(self, igdb_id: int) -> bool:
        return any(g.igdb_id == igdb_id for g in self.games) or any(
            g.igdb_id == igdb_id for g in self.bench
        )

    def add_to_bench(self, game: RankedGame) -> bool:
        if self._contains(game.igdb_id):
            return False
        self.bench.append(game)
        return True

    def add_to_ranking(self, game: RankedGame, index: int | None = None) -> bool:
        if any(g.igdb_id == game.igdb_id for g in self.games):
            return False
        self.bench = [g for g in self.bench if g.igdb_id != game.igdb_id]
        if index is None or index >= len(self.games):
            self.games.append(game)
        else:
            self.games.insert(max(0, index), game)
        return True

    def remove_from_ranking(self, index: int, *, to_bench: bool = True) -> RankedGame | None:
        if not (0 <= index < len(self.games)):
            return None
        game = self.games.pop(index)
        if to_bench and not any(g.igdb_id == game.igdb_id for g in self.bench):
            self.bench.append(game)
        return game

    def remove_from_bench(self, index: int) -> RankedGame | None:
        if not (0 <= index < len(self.bench)):
            return None
        return self.bench.pop(index)

    def find_bench_index(self, igdb_id: int) -> int:
        for i, game in enumerate(self.bench):
            if game.igdb_id == igdb_id:
                return i
        return -1

    def find_rank_index(self, igdb_id: int) -> int:
        for i, game in enumerate(self.games):
            if game.igdb_id == igdb_id:
                return i
        return -1

    def move_rank(self, from_index: int, to_index: int) -> None:
        if from_index == to_index:
            return
        if not (0 <= from_index < len(self.games)):
            return
        game = self.games.pop(from_index)
        to_index = max(0, min(to_index, len(self.games)))
        self.games.insert(to_index, game)

    def clear_ranking(self, *, to_bench: bool = True) -> None:
        if to_bench:
            for game in self.games:
                if not any(g.igdb_id == game.igdb_id for g in self.bench):
                    self.bench.append(game)
        self.games.clear()

    def clear_all(self) -> None:
        self.games.clear()
        self.bench.clear()
