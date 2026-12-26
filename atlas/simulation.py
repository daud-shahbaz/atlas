"""Single autonomous agent; configuration and mission state are separate."""
from __future__ import annotations
from dataclasses import dataclass, field
from copy import deepcopy
from .settings import Settings
from .core import Warehouse, Point, search
from .optimize import Objective, optimize

BATTERY_CAPACITY=65
RESERVE=2

@dataclass
class Robot:
    position: Point
    battery: int=BATTERY_CAPACITY
    carrying: list[str]=field(default_factory=list)
    delivered: list[str]=field(default_factory=list)
    distance: int=0
    energy: int=0
    ticks: int=0
    recharges: int=0
    replans: int=0

class Simulation:
    def __init__(self, scenario="standard", algorithm="A*", optimizer="Hill climbing",
                 seed=42, speed=6, custom=None):
        self.config = Settings(scenario, algorithm, optimizer, speed, seed)
        self.custom = deepcopy(custom)
        self.w = self._warehouse(scenario)
        self.robot=Robot(self.w.dock)
        self.pending=dict(self.w.packages)
        self.order=[]
        self.path=[]
        self.visited=[]
        self.trace=[]
        self.target=None
        self.destination=None
        self.charging=False
        self.status="ready"
        self.events=[]
        self.rule="Plan an efficient pickup sequence."
        self.plan_cost=None
        self.last_algorithm=algorithm
        self.manual_obstacles={}  # cell -> blocked/free; preserved across layouts
        self.settings_changes=0
        self._reorder()
        self.initial_cost=self.plan_cost
        self.log("Mission initialized.")
        self._plan()

    def _warehouse(self, name):
        if name == "custom":
            if self.custom is None:
                raise ValueError("Start with --layout to load a custom warehouse.")
            return deepcopy(self.custom)
        return Warehouse.scenario(name)

    @property
    def scenario(self):
        return self.config.scenario

    @property
    def algorithm(self):
        return self.config.algorithm

    @property
    def optimizer(self):
        return self.config.optimizer

    @property
    def seed(self):
        return self.config.seed

    def log(self, message):
        self.events.append({"tick":self.robot.ticks,"message":message})
        self.events=self.events[-80:]

    def _reorder(self):
        result=optimize(Objective.from_warehouse(self.w,self.robot.position,self.pending),self.optimizer,self.seed)
        self.order=result["order"]
        self.plan_cost=result["cost"]
        self.optimization=result

    def _blocked(self, message):
        self.status="blocked"
        self.rule=message
        self.path=[]
        self.log(message)

    def _set_path(self, result, name, target, label):
        self.path=result.path[:]
        self.visited=result.expanded[:]
        self.target=target
        self.destination=label
        self.last_algorithm=name
        if not result.found:
            self._blocked("No traversable route to "+label+".")
            return
        self.status="ready"
        self.log(f"{name} planned {result.steps} moves to {label} (cost {result.cost}).")

    def _plan(self):
        if self.status=="complete":
            return
        r=self.robot
        if self.charging:
            self.rule=f"Recharge first. UCS takes the cheapest path to the charger with {r.battery} units available at departure."
            charge=search(self.w,r.position,self.w.charger,"UCS")
            if not charge.found or charge.cost>r.battery:
                self.target, self.destination = self.w.charger, "CHARGE"
                self.visited = charge.expanded
                self.last_algorithm = "UCS"
                self._blocked("Charging station is unreachable with remaining battery.")
                return
            self._set_path(charge,"UCS",self.w.charger,"CHARGE")
            return
        self.order=[i for i in self.order if i in self.pending]
        if self.pending and not self.order:
            self._reorder()
        label=self.order[0] if self.order else "DOCK"
        target=self.pending[label] if self.order else self.w.dock
        chosen=search(self.w,r.position,target,self.algorithm)
        self.target, self.destination = target, label
        self.last_algorithm, self.visited = self.algorithm, chosen.expanded
        if not chosen.found:
            self._set_path(chosen,self.algorithm,target,label)
            return
        back=search(self.w,target,self.w.charger,"UCS")
        if not back.found:
            self._blocked("Cannot guarantee a return route to the charger.")
            return
        if chosen.cost+back.cost+RESERVE>r.battery:
            safest=search(self.w,r.position,target,"UCS")
            if safest.found and safest.cost+back.cost+RESERVE<=r.battery:
                self.rule=f"{self.algorithm} exceeds the safe budget. UCS needs {safest.cost} units and protects the return reserve."
                self._set_path(safest,"UCS",target,label)
                return
            if r.position==self.w.charger and r.battery==BATTERY_CAPACITY:
                self._blocked("Target is beyond the battery-safe operating range.")
                return
            self.charging=True
            self._plan()
            return
        action = f"Collect {label}" if self.order else "Unload at the dock"
        self.rule = (f"{action}. At departure, {chosen.cost} units for travel + "
                     f"{back.cost} to reach the charger + {RESERVE} reserve fit within {r.battery}.")
        self._set_path(chosen,self.algorithm,target,label)

    def step(self):
        if self.status in ("complete","blocked"):
            return
        r=self.robot
        if not self.path:
            self._plan()
        if self.status=="blocked":
            return
        if len(self.path)>1:
            next_cell=self.path[1]
            if not self.w.valid(next_cell):
                r.replans+=1
                self._plan()
                return
            cost=self.w.cost(next_cell)
            if cost>r.battery:
                self._blocked("Insufficient battery to move.")
                return
            r.position=next_cell
            r.battery-=cost
            r.distance+=1
            r.energy+=cost
            r.ticks+=cost
            self.path.pop(0)
            self.trace.append(next_cell)
        if r.position==self.target:
            if self.charging:
                r.battery=BATTERY_CAPACITY
                r.recharges+=1
                r.ticks+=8
                self.charging=False
                self.log("Charging complete (+8 ticks).")
                self.path=[]
                self._plan()
            elif self.destination in self.pending:
                package=self.destination
                r.carrying.append(package)
                self.pending.pop(package)
                self.order.remove(package)
                r.ticks+=2
                self.log(f"Picked up {package}.")
                self.path=[]
                self._plan()
            elif self.destination=="DOCK":
                r.delivered.extend(r.carrying)
                r.carrying=[]
                r.ticks+=2
                self.status="complete"
                self.path=[]
                self.rule=f"Delivered all {len(r.delivered)} packages in {r.ticks} ticks."
                self.visited=[]
                self.destination=None
                self.target=None
                self.log(f"Mission complete: {len(r.delivered)} packages delivered.")

    def configure(self, **changes):
        """Validate the entire patch before committing. No progress is replaced."""
        new = self.config.updated(changes)
        if new == self.config:
            return False
        layout_changed = new.scenario != self.scenario
        optimizer_changed = new.optimizer != self.optimizer
        needs_plan = layout_changed or optimizer_changed or new.algorithm != self.algorithm
        if layout_changed:
            candidate=self._warehouse(new.scenario)
            if (candidate.width,candidate.height,candidate.dock,candidate.charger,candidate.packages)!=(
                    self.w.width,self.w.height,self.w.dock,self.w.charger,self.w.packages):
                raise ValueError("Incompatible mission layout. Explicitly reset to change task locations.")
            for cell,blocked in self.manual_obstacles.items():
                if blocked:
                    candidate.obstacles.add(cell)
                else:
                    candidate.obstacles.discard(cell)
            protected={self.robot.position,candidate.dock,candidate.charger,*self.pending.values()}
            if any(not candidate.valid(cell) for cell in protected):
                raise ValueError("Layout would block the robot or a required location. Try again after moving it.")
            # Validate the entire candidate before changing the active map.
            self.w=candidate
        self.config = new
        self.settings_changes+=1
        self.log("Settings updated · " + " / ".join(f"{k} = {v}" for k,v in changes.items()))
        if not needs_plan or self.status=="complete":
            return True
        self.robot.replans+=1
        self.status="ready"
        self.path=[]
        if layout_changed or optimizer_changed:
            self._reorder()
        self._plan()
        return True

    def toggle_obstacle(self, p: Point):
        if self.status=="complete":
            raise ValueError("Reset before editing a completed mission.")
        if p in self.w.obstacles:
            self.w.obstacles.remove(p)
            self.manual_obstacles[p]=False
            verb="Removed"
        else:
            protected={self.robot.position,self.w.dock,self.w.charger,*self.pending.values()}
            if not self.w.valid(p) or p in protected:
                raise ValueError("Choose a floor cell, not a protected location.")
            self.w.obstacles.add(p)
            self.manual_obstacles[p]=True
            verb="Added"
        self.robot.replans+=1
        self.status="ready"
        self.log(f"{verb} obstruction at {p} — replanning.")
        self.path=[]
        self._reorder()
        self._plan()

    def state(self):
        w,r=self.w,self.robot
        return dict(speed=self.config.speed,has_custom=self.custom is not None,scenario=self.scenario,algorithm=self.algorithm,optimizer=self.optimizer,seed=self.seed,
            map=dict(width=w.width,height=w.height,shelves=sorted(w.shelves),rough=sorted(w.rough),
                     obstacles=sorted(w.obstacles),dock=w.dock,charger=w.charger,packages=w.packages),
            robot=dict(position=r.position,battery=r.battery,capacity=BATTERY_CAPACITY,carrying=r.carrying,
                       delivered=r.delivered,distance=r.distance,energy=r.energy,ticks=r.ticks,
                       recharges=r.recharges,replans=r.replans),
            pending=self.pending,order=self.order,path=self.path,visited=self.visited,trace=self.trace,target=self.target,
            destination=self.destination,status=self.status,rule=self.rule,last_algorithm=self.last_algorithm,
            charging=self.charging,events=self.events,plan_cost=self.plan_cost,initial_cost=self.initial_cost,
            optimization=self.optimization,settings_changes=self.settings_changes)
