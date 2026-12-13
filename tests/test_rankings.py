"""The label and copy experiment uses no search provider or live website."""

import json

import pytest

from b2a.visibility import rankings


def experiment(count=3, **patch):
    answer = {"brand": "Fieldwork", "competitors": {"Junction": True}}
    report = {
        "domain": "fieldwork.example",
        "identity": {"brand": "Fieldwork", "aliases": ["Field Work"], "domains": []},
    }
    trial = {
        "question": "Which bag suits a commuter?",
        "target": 2,
        "documents": [
            {"quote": "The Junction pack offers 20 L of storage."},
            {"quote": "Field Work makes the Drift bag. It carries 22 L. See https://fieldwork.example/bag."},
            *[{"quote": f"Rival {i} carries {24 + i} L."} for i in range(count - 2)],
        ],
        "proposal": "The Drift by Fieldwork carries 22 liters for a commute.",
    }
    body = rankings.Setup(**({"engine": "Assistant", "alias": "Elmora", "terms": ["Drift"]} | patch))
    return trial, rankings.prepare(report, answer, trial, body)


@pytest.mark.parametrize("size", [2, 3, 4, 5])
def test_all_offers_rotate_and_only_name_and_wording_change_within_order(size):
    t, s = experiment(size)
    assert len(s["blocks"]) == size
    for slot in range(size):
        assert sorted(block["order"][slot] for block in s["blocks"]) == list(range(size))
    assert sorted(b["target"] for b in s["blocks"]) == list(range(1, size + 1))
    for i, block in enumerate(s["blocks"]):
        packet = rankings.prompts(t, s)
        assert packet["index"] == i and rankings.prompts(t, s) == packet
        assert set(block["arms"]) == set(rankings.ARMS)
        samples = {}
        for label, prompt in zip(block["arms"], packet["prompts"]):
            assert "Do not search" in prompt
            assert "Field Work" not in prompt and "Drift" not in prompt and "https://" not in prompt
            assert "fieldwork.example" not in prompt and t["question"] in prompt
            if label.startswith("masked"):
                assert "Fieldwork" not in prompt and "Elmora" in prompt
            else:
                assert "Elmora" not in prompt and "Fieldwork" in prompt
            samples[label] = json.loads(prompt.split("\n\n", 1)[1])["offers"]
        for d in range(size):
            texts = {label: rows[d]["excerpt"] for label, rows in samples.items()}
            if d == block["target"] - 1:
                assert len(set(texts.values())) == 4
                for wording in ("original", "revision"):
                    assert (
                        texts["named_" + wording].replace("Fieldwork", "Elmora") == texts["masked_" + wording]
                    )
            else:
                assert len(set(texts.values())) == 1
        rankings.record(
            t, s, rankings.Record(token=packet["token"], replies=[json.dumps(list(range(1, size + 1)))] * 4)
        )
        if i < size - 1:
            assert s["summary"] is None
    summary = s["summary"]
    assert set(summary["means"].values()) == {(size + 1) / 2}
    for k in ("wording_named", "wording_masked", "name_original", "name_revision", "interaction"):
        assert summary[k] == 0
    with pytest.raises(ValueError, match="complete"):
        rankings.prompts(t, s)


def test_positive_gain_means_better_rank_and_interaction_has_a_direction():
    t, s = experiment(4)
    desired = dict(named_original=3, named_revision=1, masked_original=4, masked_revision=3)
    for block in s["blocks"]:
        target = block["target"]
        replies = []
        for arm in block["arms"]:
            order = [k for k in range(1, 5) if k != target]
            order.insert(desired[arm] - 1, target)
            replies.append(json.dumps(order))
        token = rankings.prompts(t, s)["token"]
        rankings.record(t, s, rankings.Record(token=token, replies=replies))
    assert s["summary"] == {
        "means": desired,
        "name_original": 1,
        "name_revision": 2,
        "wording_named": 2,
        "wording_masked": 1,
        "interaction": 1,
    }
    rankings.undo(s, s["version"])
    assert s["summary"] is None and rankings.prompts(t, s)["index"] == 3
    with pytest.raises(ValueError, match="changed"):
        rankings.record(t, s, rankings.Record(token=token, replies=replies))


@pytest.mark.parametrize(
    "bad",
    [
        "not ranked",
        "[]",
        "[1,2,2]",
        "[3,2,1,0]",
        "[-1,2,3]",
        "[true,2,3]",
        "[1.0,2,3]",
        '["1",2,3]',
        "1,2,3",
        "[1,2,3] extra",
        "[1,2]",
        " " * 500,
    ],
)
def test_rejects_ambiguous_or_incomplete_rankings_without_partial_save(bad):
    t, s = experiment()
    with pytest.raises(ValueError, match="Reply C"):
        rankings.record(
            t,
            s,
            rankings.Record(
                token=rankings.prompts(t, s)["token"], replies=["[1,2,3]", "[1,2,3]", bad, "[1,2,3]"]
            ),
        )
    assert s["version"] == 0 and "ranks" not in s["blocks"][0]


@pytest.mark.parametrize(
    "patch",
    [
        {"alias": "Junction"},
        {"alias": "Fieldwork"},
        {"alias": "Field Work"},
        {"alias": "Drift"},
        {"alias": "123"},
        {"alias": "https://example.com"},
        {"terms": ["NotPresent"]},
        {"terms": ["22"]},
        {"terms": ["Drift", "DRIFT"]},
        {"terms": ["Fieldwork"]},
        {"engine": " "},
        {"alias": "commuter"},
    ],
)
def test_reject_visible_and_overlapping_names(patch):
    with pytest.raises(ValueError):
        experiment(**patch)
