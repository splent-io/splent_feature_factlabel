"""Each batch the search indexes gets its own values."""

from splent_io.splent_feature_factlabel import facets


def test_a_list_in_the_place_of_another_is_not_taken_for_it(monkeypatch):
    monkeypatch.setattr(facets, "_last", {})
    # Each list is gone when the next is made, so Python reuses its address.
    found = [facets._once_per_batch("files", list, [n]) for n in range(50)]
    assert found == [[n] for n in range(50)]
