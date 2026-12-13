"""Manual paired tests change one source and must never masquerade as live discovery."""

import json

import pytest
from fastapi.testclient import TestClient

import server
from b2a.visibility import network, storage, trials

ROOT = "/api/visibility/audits"
OUTSIDE = {
    "url": "https://store.example.com/path",
    "quote": "The rival has a 20 L bag and a removable waist strap.",
}


@pytest.fixture
def trial_workspace(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "trials.sqlite")
    monkeypatch.setattr(network, "fetch", lambda *a, **kw: pytest.fail("No network requests in a copy test."))
    with TestClient(server.app) as c:
        result = c.post(
            ROOT,
            json={
                "name": "Drift bag",
                "description": "A 20 L backpack for commuters. A removable waist strap keeps the load close.",
            },
        ).json()
        path = ROOT + "/" + result["id"]
        answer = c.post(
            path + "/answers",
            json={
                "text": "Look for a removable strap.",
                "engine": "Assistant",
                "prompt": "Which backpack has a removable waist strap?",
                "brand": "Drift",
            },
        ).json()["answers"][0]
        base = path + "/answers/" + answer["id"]
        original = c.get(base + "/opportunity").json()["evidence"][0]
        proposal = "You can take the waist strap off the Drift commuter bag when you ride the train."
        assert (
            c.put(
                base + "/experiment",
                json={"method": "clarity", "proposal": proposal, "proof": [original["id"]]},
            ).status_code
            == 200
        )
        options = c.get(base + "/opportunity").json()["trial_options"]
        body = {"version": options["version"], "original": options["originals"][0]["id"], "pasted": [OUTSIDE]}
        yield c, path, base, body


def test_fixed_packet_only_target_changes_and_runs_never_enter_discovery(trial_workspace):
    c, path, base, body = trial_workspace
    previous = c.get(path).json()
    created = c.post(base + "/trials", json=body)
    assert created.status_code == 201, created.text
    t = created.json()["answers"][0]["trials"][0]
    index = t["target"] - 1
    trial = base + "/trials/" + t["id"]
    tasks = c.get(trial + "/prompts").json()

    def packet(label):
        instructions, data = tasks[label].split("\n\n", 1)
        return instructions, json.loads(data)

    prefix, a = packet("a")
    prefix2, b = packet("b")
    assert prefix == prefix2 and "Do not search" in prefix
    assert a["question"] == b["question"] == t["question"]
    assert a["documents"][1 - index] == b["documents"][1 - index]
    assert a["documents"][1 - index]["excerpt"] == OUTSIDE["quote"]
    assert packet(tasks["revision"])[1]["documents"][index]["excerpt"] == t["proposal"]
    a["documents"][index].pop("excerpt")
    b["documents"][index].pop("excerpt")
    assert a == b
    assert "https://" not in tasks["a"] and "https://" not in tasks["b"]
    assert c.post(base + "/trials", json=body).status_code == 409
    run = {
        "engine": "Test model",
        "a": "A single option [1].",
        "b": "Here are two [1][2].",
        "token": tasks["token"],
        "ratings": {"diversity": "tie", "uniqueness": "a"},
    }
    response = c.post(trial + "/runs", json=run)
    assert response.status_code == 201, response.text
    result = response.json()
    sample = result["answers"][0]["trials"][0]["runs"][0]
    assert sample["revised"]["text"] == run[tasks["revision"]]
    assert sample["ratings"] == run["ratings"] and sample["original"]["cited"] is not None
    assert result["metrics"] == previous["metrics"] and result["summary"] == previous["summary"]
    assert len(result["answers"]) == 1
    again = c.get(trial + "/prompts").json()
    assert again["revision"] != tasks["revision"] and again["a"] == tasks["b"] and again["b"] == tasks["a"]
    assert c.post(trial + "/runs", json=run).status_code == 409
    assert c.post(trial + "/runs", json=run | {"token": again["token"]}).status_code == 201
    # Editing or deleting a proposal cannot silently modify a recorded comparison.
    assert c.delete(base + "/experiment").status_code == 200
    assert c.get(path).json()["answers"][0]["trials"][0]["proposal"] == t["proposal"]
    after = c.delete(trial + "/runs/" + sample["id"]).json()["answers"][0]["trials"][0]
    assert len(after["runs"]) == 1 and after["runs"][0]["id"] != sample["id"]
    result = c.delete(trial).json()
    assert result["answers"][0]["trials"] == [] and c.get(trial + "/prompts").status_code == 404
    assert "experiment" not in result["answers"][0] and result["metrics"] == previous["metrics"]


@pytest.mark.parametrize(
    "patch",
    [
        {"pasted": []},
        {"pasted": [OUTSIDE, OUTSIDE]},
        {"pasted": [OUTSIDE] * 5},
        {"pasted": [OUTSIDE | {"url": "127.0.0.1"}]},
        {"original": "9" * 24},
        {"version": "0" * 24},
        {"selected": ["made-up"]},
        {"role": "outside"},
    ],
)
def test_invalid_comparison_never_saves(trial_workspace, patch):
    c, path, base, body = trial_workspace
    assert c.post(base + "/trials", json=body | patch).status_code in (422, 409)
    assert "trials" not in c.get(path).json()["answers"][0]


def test_trial_ignores_copied_self_and_requires_version(trial_workspace):
    c, path, base, body = trial_workspace
    data = c.get(path).json()
    data["domain"] = "example.com"
    a = data["answers"][0]
    with pytest.raises(ValueError, match="outside"):
        trials.prepare(data, a, trials.Setup(**body))
    c.put(
        base + "/experiment",
        json={"method": "limitations", "proposal": "Removable strap applies to one model."},
    )
    assert c.post(base + "/trials", json=body).status_code == 409


@pytest.mark.parametrize(
    "text",
    [
        "No references",
        "One source [7].",
        "One source [1] and another [0].",
        "[1] First item",
        "See [1-2].",
        "One source [1].\nSources:\n[1] Target",
        "Only https://example.org/page",
        "See [1](https://example.org).",
    ],
)
def test_unknown_or_malformed_references_never_give_a_zero(text):
    result = trials.measure({"target": 1, "documents": [{}, {}]}, text)
    assert result["exposure"] is result["cited"] is None and result["reason"]


def test_attributed_share_deduplication_and_true_zero():
    t = {"target": 1, "documents": [{}, {}]}
    for tag in ("[1][1][2]", "[2, 1]", "[1] [2]"):
        r = trials.measure(t, f"Other item [2]. This item {tag}.")
        assert r["cited"] and r["exposure"] == {
            "positions": [2],
            "total_words": 4,
            "attributed_words": 1,
            "sentences": 2,
            "word_share": 25.0,
            "weighted_share": 15.2,
        }
    r = trials.measure(t, "This item [2].")
    assert r["cited"] is False and r["exposure"]["word_share"] == 0


def test_only_review_dimensions_and_well_formed_pairs(trial_workspace):
    c, _, base, body = trial_workspace
    trial = base + "/trials/" + c.post(base + "/trials", json=body).json()["answers"][0]["trials"][0]["id"]
    token = c.get(trial + "/prompts").json()["token"]
    good = {"token": token, "engine": "Model A", "a": "This item [1].", "b": "No citation."}
    for bad in (
        {"a": ""},
        {"engine": ""},
        {"ratings": {"unknown": "a"}},
        {"ratings": {"influence": "win"}},
        {"b": "a" * 12001},
    ):
        assert c.post(trial + "/runs", json=good | bad).status_code == 422
    assert c.post(trial + "/runs", json=good).status_code == 201


def test_example_has_one_saved_comparison_and_cannot_be_edited(trial_workspace):
    c, *_ = trial_workspace
    demo = c.get(ROOT + "/geo-example").json()
    a = demo["answers"][1]
    trial = a["trials"][0]
    assert trial["runs"][0]["original"]["cited"] is False
    assert trial["runs"][0]["revised"]["cited"]
    assert any(p["role"] == "competitor" for p in trial["documents"])
    endpoint = ROOT + "/geo-example/answers/" + a["id"] + "/trials/" + trial["id"]
    assert c.get(endpoint + "/prompts").status_code == 200
    assert c.delete(endpoint).status_code == 404


def test_rankings_persist_separately_and_reject_duplicate_submission(trial_workspace):
    c, path, base, body = trial_workspace
    baseline = c.get(path).json()
    t = c.post(base + "/trials", json=body).json()["answers"][0]["trials"][0]
    endpoint = base + "/trials/" + t["id"] + "/rankings"
    setup = {"alias": "Elmora", "engine": "Study model", "context": "English, search off"}
    assert c.post(endpoint, json=setup | {"alias": "Drift"}).status_code == 409
    assert c.post(endpoint, json=setup | {"terms": ["Unknown"]}).status_code == 409
    created = c.post(endpoint, json=setup)
    assert created.status_code == 201, created.text

    def study(result):
        return result.json()["answers"][0]["trials"][0]["rankings"][0]

    initial = study(created)
    uri = endpoint + "/" + initial["id"]
    assert c.delete(uri + "/last/0").status_code == 409
    a = c.get(uri + "/prompts").json()
    assert len(a["prompts"]) == 4
    # The frozen comparison survives later changes to the proposal.
    assert c.delete(base + "/experiment").status_code == 200
    assert c.get(uri + "/prompts").json() == a
    record = {"token": a["token"], "replies": ["[1,2]"] * 4}
    assert c.post(uri + "/orders", json=record | {"replies": ["[1,2]"] * 3}).status_code == 422
    assert c.post(uri + "/orders", json=record | {"replies": ["[1,1]"] * 4}).status_code == 409
    first = c.post(uri + "/orders", json=record)
    assert first.status_code == 201 and study(first)["summary"] is None
    assert c.post(uri + "/orders", json=record).status_code == 409
    b = c.get(uri + "/prompts").json()
    assert b["token"] != a["token"]
    scored = c.post(uri + "/orders", json=record | {"token": b["token"]})
    assert scored.status_code == 201 and study(scored)["summary"]["interaction"] == 0
    assert c.get(uri + "/prompts").status_code == 409
    assert c.delete(uri + "/last/1").status_code == 409
    assert study(c.delete(uri + "/last/2"))["summary"] is None
    state = c.get(path).json()
    assert state["summary"] == baseline["summary"] and state["metrics"] == baseline["metrics"]
    assert len(state["answers"]) == 1 and not state["answers"][0]["trials"][0]["runs"]
    assert not c.delete(uri).json()["answers"][0]["trials"][0]["rankings"]
    assert c.delete(uri).status_code == 409
