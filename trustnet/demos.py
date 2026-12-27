"""Vouching, shown on separate copies of the simulation.

Run `python -m trustnet.demos`. A trusted agent vouches for a newcomer, who then
covers the locks while SafeWatch and LockBox are off duty.
"""

from trustnet.agents import BUILDING_AGENT
from trustnet.attacks import RogueWorker, Run, World, before_and_after, film, frame
from trustnet.messages import create_message

NEWCOMER, SPONSOR = "FreshGuard", "Sentinel"


def vouching(good_work: bool) -> Run:
    world, run = World(True), Run(True)
    newcomer = world.register(NEWCOMER, "Fresh Ltd", ("locks",))
    sponsor = world.cast[SPONSOR]
    before = world.scores(NEWCOMER, SPONSOR)

    answer = world.network.incoming(create_message(
        sponsor, "network", "vouch", {"newcomer": newcomer.agent_id}))
    run.steps.append((f"{SPONSOR} signs a vouch for {NEWCOMER}",
                      f"{answer}. {NEWCOMER}: {before[NEWCOMER]:.1f} -> "
                      f"{world.score(NEWCOMER):.1f}"))

    run.frames.append(frame(world, "office", SPONSOR, f"I vouch for {NEWCOMER}.",
                            f"{NEWCOMER} starts at {world.score(NEWCOMER):.0f}", True,
                            (NEWCOMER, SPONSOR)))

    for name in ("SafeWatch", "LockBox"):
        world.store.set_stopped(world.cast[name].agent_id, True)
    run.steps.append(("SafeWatch and LockBox, the locks agents, are off duty",
                      "stopped by the operator, so the newcomer gets the job"))

    if not good_work:
        world.workers[newcomer.agent_id] = RogueWorker(newcomer, world.store, "office")
    job = world.store.new_job(world.cast[BUILDING_AGENT].agent_id)
    film(world, "office", run, (NEWCOMER, SPONSOR))
    result = world.network.run_task(job, "locks")
    world.store.finish_job(job)
    run.steps.append((f"{NEWCOMER} does the job" + ("" if good_work else
                      " but leaves the back door open"),
                      "confirmed by the sensors" if result.status == "passed"
                      else "failed the sensor check, handed to the manager"))
    run.scores = before_and_after(before, world)
    return run


def main() -> None:
    print("Everything is simulated. The simulated manager approves every request.")
    for good_work in (True, False):
        run = vouching(good_work)
        print(f"\n=== Vouching: the newcomer does {'good' if good_work else 'bad'} work ===")
        for tried, happened in run.steps:
            print(f"  - {tried}\n    {happened}")
        for agent, (old, new) in run.scores.items():
            print(f"  score of {agent}: {old:.1f} -> {new:.1f}")


if __name__ == "__main__":
    main()
