from pathlib import Path
from tempfile import TemporaryDirectory

from engine import Engine


def exercise(path):
    engine = Engine(path)
    assert engine.snapshot(["/root"]) == [0, [[0, 0]]]
    assert engine.apply("seed", [
        ["put", "/root", 3, [], [["/data", "*.txt", "none", "/default"]]],
        ["put", "/default", -5, ["/root"], []],
    ]) == 1
    assert engine.snapshot(["/root", "/default"]) == [1, [[2, -2], [2, -2]]]
    assert engine.apply("hot", [["put", "/data/x.txt", 20, [], []]]) == 2
    engine.close()
    engine = Engine(path)
    assert engine.apply("seed", []) == 1
    assert engine.snapshot(["/root", "/default"]) == [2, [[1, 3], [2, -2]]]
    engine.close()


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        exercise(str(Path(directory) / "graph"))
    print("smoke passed")
