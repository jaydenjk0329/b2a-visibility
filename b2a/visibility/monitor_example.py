"""Read-only walkthrough. No credentials, outbound requests or real commerce data."""

from datetime import date, timedelta

from . import answers, revenue
from .benchmark import Plan
from .example import DEMO, example

QUESTIONS = [
    ("Everyday", "Which commuter backpacks should I shortlist for cycling to work?"),
    ("Laptop fit", "Which commuter bags fit a 16-inch laptop under $120?"),
    ("Returns", "Which backpacks have free returns within 30 days?"),
    ("Rain", "Which commuter bags have published rain tests?"),
    ("Capacity", "Which everyday packs have a capacity around 22 liters?"),
    ("Budget", "Which cycling bags cost less than $100?"),
]
WEEK = {
    "Example A": ["pjjmbp", "ppjmbp", "pphmbp", "mpbjbp", "mphjpm", "pphmpj", "pjhmmb"],
    "Example B": ["bpjmjb", "bpjmjj", "pphmjj", "jphmjb", "bpjmjp", "bphmjp", "mphmjp"],
}
FACTS = [
    "It is designed for cyclists.",
    "The padded sleeve fits a 16-inch laptop and the pack costs $98.",
    "It offers 30-day returns. Check whether your purchase qualifies.",
    "The maker reports a 10-minute spray test in light rain.",
    "It has 22 liters of space.",
    "The listed price is $98.",
]
START = date(2026, 6, 8)


def _reply(i, code):
    guide = "https://carryguide.example/commuter-packs"
    if code == "p":
        return f"I’d pick the Fieldwork Drift. {FACTS[i]} {DEMO.url}", "recommended", [DEMO.source_url]
    if code == "m":
        return (
            f"Fieldwork is an option. {FACTS[i]} Compare it with Bridge before deciding.",
            "considered",
            [guide],
        )
    if code == "h":
        return (
            "Fieldwork offers free returns on full-price packs within 30 days. https://fieldwork.example/returns",
            "considered",
            [guide],
        )
    if code == "b":
        return (
            "Consider Bridge’s commuter range. Check the current price and the exact version.",
            "absent",
            ["https://bridge.example/collection"],
        )
    if i == 1:
        return (
            "Junction has a padded sleeve, but its 15-inch limit misses the required fit. I could not verify another pack under budget.",
            "absent",
            ["https://junction.example/bags/metro"],
        )
    return (
        "I’d compare Junction with other city packs. Check the current specifications for your commute.",
        "absent",
        [guide, "https://junction.example/bags/metro"],
    )


def _orders(report):
    header = "order_id,date,landing_page,session_source,gross,refunds,currency\n"
    data = []
    for period, counts in enumerate(((4, 2, 1, 1), (7, 3, 2, 1))):
        rows = header
        start = START + timedelta(days=7 * (period - 1))
        index = 0
        for source, count in zip(("chatgpt.com", "perplexity.ai", "claude.ai", "gemini.google.com"), counts):
            for _ in range(count):
                day = start + timedelta(days=index % 7)
                refund = 98 if period and index == 0 else 0
                rows += f"example{index},{day},{DEMO.url},{source},98,{refund},USD\n"
                index += 1
        entry = revenue.File(
            start=start.isoformat(), end=(start + timedelta(days=6)).isoformat(), currency="USD", table=rows
        )
        item = revenue.preview(report, entry)["row"]
        data.insert(0, {**item, "id": f"demo-{period}", "created_at": item["end"] + "T23:45:00+00:00"})
    return data


def monitor_example():
    report = example(True)
    report.update(id="monitor-example", created_at="2026-06-07T17:00:00+00:00", monitor_runs=[])
    report["brief"]["previous_id"] = ""
    plan = Plan(
        brand="Fieldwork",
        competitors=["Junction", "Bridge"],
        questions=[
            {"prompt": prompt, "segment": label, "intent": "specific" if i else "broad"}
            for i, (label, prompt) in enumerate(QUESTIONS)
        ],
    )
    report["benchmark"] = plan.model_dump()
    for day in range(7):
        event = START + timedelta(days=day)
        rid = f"{day + 1:032x}"
        stamp = f"{event}T14:00:00+00:00"
        report["monitor_runs"].append(
            {
                "id": rid,
                "schedule": "fictional",
                "name": f"Day {day + 1} · {event.isoformat()}",
                "started_at": stamp,
                "updated_at": stamp,
                "scheduled_at": stamp,
                "local_date": event.isoformat(),
                "expected": 12,
                "attempted": 12,
                "saved": 12,
                "failures": {},
                "status": "complete",
            }
        )
        for engine, days in WEEK.items():
            for i, code in enumerate(days[day]):
                text, verdict, links = _reply(i, code)
                review = {"verdict": verdict, "note": ""}
                if i == 0 and verdict == "recommended":
                    position = 2 if day in (1, 6) else 1
                    rank = "first" if position == 1 else "second"
                    text = f"I’d rank the Fieldwork Drift {rank} for cycling to work. {FACTS[i]} {DEMO.url}"
                    review["position"] = position
                q = answers.SearchQuestion(
                    **plan.questions[i].model_dump(), brand=plan.brand, competitors=plan.competitors
                )
                a = answers.import_answer(
                    answers.ImportAnswer(
                        **q.model_dump(exclude={"provider"}),
                        engine=engine,
                        text=text,
                        sources=links,
                        context="US · Fictional study",
                        search_setting="on",
                    ),
                    DEMO.url,
                )
                a.update(
                    round_id=rid,
                    monitor_run=rid,
                    id=f"sample-{day}-{engine[-1]}-{i}",
                    created_at=stamp,
                    review=review,
                )
                report["answers"].insert(0, a)
    report["revenue"] = _orders(report)
    return report
