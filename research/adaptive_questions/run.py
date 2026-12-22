"""Run the experiment.  AQ_URL and AQ_API_KEY come from the environment (never committed).

    python run.py --smoke                 # 1 persona x 3 conditions x 2 tickets
    python run.py --seeds 3               # full run -> results/runs.jsonl (resumable through the cache)
    python run.py --conditions scenario   # extra conditions -> results/runs_scenario.jsonl
"""
import argparse
import asyncio
import os
import pathlib
import time

import aq


async def main(a):
    llm = aq.LLM(os.environ["AQ_URL"], os.environ["AQ_API_KEY"], a.concurrency)
    tickets, gaps = aq.load_data()
    personas = list(aq.PERSONAS)
    if a.smoke:
        tickets, personas, seeds = tickets[:1] + tickets[-1:], personas[:1], [0]
    else:
        seeds = list(range(a.seeds))
    out = pathlib.Path(__file__).parent / "results"
    out.mkdir(exist_ok=True)
    conds = a.conditions.split(",") if a.conditions else aq.CONDITIONS[:3]
    path = out / ("smoke.jsonl" if a.smoke else f"runs_{'_'.join(conds)}.jsonl" if a.conditions else "runs.jsonl")
    t0 = time.time()
    with path.open("w") as log:
        jobs = [aq.run(llm, tickets, gaps, p, c, s, log) for p in personas for c in conds for s in seeds]

        async def tick():
            while True:
                await asyncio.sleep(60)
                n = sum(1 for _ in path.open())
                print(f"{time.time() - t0:5.0f}s  episodes {n}/{len(jobs) * len(tickets)}  calls {llm.calls}  "
                      f"cache hits {llm.hits}", flush=True)

        ticker = asyncio.create_task(tick())
        await asyncio.gather(*jobs)
        ticker.cancel()
    print(f"done in {time.time() - t0:.0f}s, {llm.calls} calls, {llm.hits} cache hits -> {path}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--seeds", type=int, default=3)
    p.add_argument("--concurrency", type=int, default=64)
    p.add_argument("--conditions", default="", help="comma-separated; default: baseline,random,adaptive")
    asyncio.run(main(p.parse_args()))
