"""Terminal-only demonstration, including optional live algorithm switch."""
import argparse
import json
from .core import ALGORITHMS, SCENARIOS, compare_search
from .optimize import OPTIMIZERS, Objective, compare_optimization
from .simulation import Simulation

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scenario",choices=SCENARIOS,default="standard")
    p.add_argument("--algorithm",choices=ALGORITHMS,default="A*")
    p.add_argument("--optimizer",choices=OPTIMIZERS,default="Hill climbing")
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--compare",action="store_true")
    p.add_argument("--switch-step",type=int,default=None,help="Step index at which to switch algorithm")
    p.add_argument("--switch-to",choices=ALGORITHMS,default="UCS")
    p.add_argument("--obstacle",nargs=3,type=int,metavar=("STEP","X","Y"))
    args=p.parse_args()
    s=Simulation(args.scenario,args.algorithm,args.optimizer,args.seed)
    if args.compare:
        print("Search comparison:")
        for row in compare_search(s.w,s.robot.position,s.target):
            print(row["algorithm"],"cost",row["cost"],"steps",row["steps"],"expanded",row["expanded"],"ms",row["time_ms"],"KiB",row["peak_kb"])
        print("Pickup optimization:")
        for row in compare_optimization(Objective.from_warehouse(s.w,s.robot.position,s.pending),s.seed):
            print(row["algorithm"],"cost",row["cost"],"order",row["order"])
    printed=set()
    for i in range(1000):
        if args.switch_step==i:
            s.configure(algorithm=args.switch_to)
        if args.obstacle and i==args.obstacle[0]:
            s.toggle_obstacle(tuple(args.obstacle[1:]))
        s.step()
        for e in s.events:
            key=(e["tick"],e["message"])
            if key not in printed:
                print(f"T+{e['tick']:03} | {e['message']}")
                printed.add(key)
        if s.status in ("complete","blocked"):
            break
    print(json.dumps({"status":s.status,**s.state()["robot"],"settings_changes":s.settings_changes},indent=2))
    return 0 if s.status=="complete" else 1

if __name__=="__main__":
    raise SystemExit(main())
