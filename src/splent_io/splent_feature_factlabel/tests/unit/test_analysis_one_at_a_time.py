"""Fact labels are computed one at a time.

The characterization builds BDDs with CUDD, whose manager the process shares,
and background tasks run in threads: two at once failed with
"u.manager != self.manager" while seeding.
"""

import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace

from splent_io.splent_feature_factlabel import services


def test_two_threads_never_compute_at_the_same_time(monkeypatch):
    running, peak = [0], [0]
    guard = threading.Lock()

    def characterize(path, light_fact_label=False):
        with guard:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.05)
        with guard:
            running[0] -= 1
        return SimpleNamespace(metadata=SimpleNamespace(), to_json=lambda: {})

    class Storage:
        @contextmanager
        def local_file(self, hubfile):
            yield "model.uvl"

    monkeypatch.setattr(
        services.FMCharacterization, "from_path", staticmethod(characterize)
    )
    monkeypatch.setattr(services, "StorageService", Storage)
    hubfile = SimpleNamespace(
        name="model.uvl",
        get_dataset=lambda: SimpleNamespace(get_zenodo_metadata=lambda: {}),
    )
    threads = [
        threading.Thread(
            target=services.FactlabelService.get_characterization,
            args=(object.__new__(services.FactlabelService), hubfile),
        )
        for _ in range(4)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert peak[0] == 1
