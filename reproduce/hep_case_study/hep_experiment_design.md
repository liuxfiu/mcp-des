# MCP-DES HEP Case Study: Experiment Design Document

## Objective
Demonstrate that MCP-DES can generate a valid orthopaedic elective planning model
from natural language alone, iterating until results match published HEP validation.

## Methodology

### Phase 1: Simulated Interaction (Current)
Document the expected iteration structure based on domain analysis of HEP.
No LLM calls — just structured logging of what the interaction should look like.

### Phase 2: Real MCP Server (Future)
Run actual experiment with live MCP-DES server and LLM parsing.
Compare results against this design document.

---

## Available Templates (Baseline)

**Primitives:**
- EntityGenerator
- ResourcePool
- Store
- EventScheduler

**Composites:**
- MMcQueue
- InventorySystem
- AssemblyStation
- ForkJoin
- BatchProcess

**No healthcare-specific templates exist.**

---

## Iteration 1: Initial Description

### User Input (Hospital Planner)
```
I need to plan capacity for orthopaedic elective surgeries. We have 4 operating 
theatres that run Monday to Friday with 3 sessions per day. We do 5 types of 
surgery: primary hip replacements, primary knee replacements, unicompartmental 
knee replacements, revision hip replacements, and revision knee replacements.

Primary hips stay about 4.4 days on average, primary knees about 4.7 days, 
unicompartmental knees about 2.9 days, revision hips about 6.9 days, and 
revision knees about 7.2 days.

We have 40 beds. About 7.6% of patients have delayed discharge, and when that 
happens they stay an extra 16.5 days on average.

I want to simulate 70 days of operation with a 35-day warm-up.
```

### Expected MCP-DES Response
**Intent Recognition:**
- Primary: HealthcareCapacityPlanning
- Secondary: SurgeryScheduling, WardManagement

**Template Matching:**
- Best match: MMcQueue (theatres as servers, ward as secondary resource)
- Confidence: ~0.6 (partial match)

**Generated Model:**
```python
# Simplified model from Iteration 1
class BasicOrthopaedicModel:
    def __init__(self):
        self.theatres = ResourcePool(capacity=4)  # 4 theatres
        self.beds = ResourcePool(capacity=40)     # 40 beds
        # Simplified: single surgery type with average LOS
        self.surgery_generator = EntityGenerator(
            inter_arrival=calculate_session_arrivals()
        )
```

**Issues Identified:**
1. ❌ No day-of-week scheduling (assumes uniform arrivals)
2. ❌ No surgery type differentiation
3. ❌ No session allocation logic
4. ❌ LOS is deterministic (no distributions)
5. ❌ Delay discharge not modeled

**Validation Result:**
- Bed utilization: ~45% (HEP reference: 75-80%)
- Throughput: ~200 surgeries (HEP reference: ~375)
- **Verdict: FAIL** — missing scheduling logic

---

## Iteration 2: Theatre Schedule Refinement

### User Input (Refinement)
```
The theatre schedule is more complex. We have different session types:
- "2P_or_1R" sessions can do either 2 primary surgeries OR 1 revision
- "1P" sessions do 1 primary surgery

Our weekly schedule is:
- Monday: 2P_or_1R, 2P_or_1R, 1P
- Tuesday: 2P_or_1R, 2P_or_1R, 1P
- Wednesday: 2P_or_1R, 2P_or_1R, 1P
- Thursday: 2P_or_1R, 2P_or_1R, 1P
- Friday: 2P_or_1R, 2P_or_1R, 1P
- Saturday, Sunday: no sessions

The surgery mix is about 51% primary hip, 38% primary knee, 11% unicompartmental 
knee for primaries. For revisions, it's 55% hip and 45% knee.
```

### Expected MCP-DES Response
**Dynamic Template Generation Required:**
```python
# New composite: FlexibleTheatreSession
class FlexibleTheatreSession(Composite):
    """
    Theatre session that can handle flexible surgery allocation.
    Either 2 primary surgeries OR 1 revision surgery per session.
    """
    parameters = {
        "session_type": "2P_or_1R" | "1P",
        "primary_mix": {"p_hip": 0.51, "p_knee": 0.38, "uni_knee": 0.11},
        "revision_mix": {"r_hip": 0.55, "r_knee": 0.45}
    }
```

**Generated Model:**
```python
class ScheduleAwareOrthopaedicModel:
    def __init__(self):
        # Weekly schedule with session types
        self.schedule = SurgerySchedule({
            "Monday": ["2P_or_1R", "2P_or_1R", "1P"],
            "Tuesday": ["2P_or_1R", "2P_or_1R", "1P"],
            ...
        })
        self.theatres = FlexibleTheatreSessionPool(capacity=4)
        self.beds = ResourcePool(capacity=40)
```

**Issues Identified:**
1. ✅ Day-of-week scheduling captured
2. ✅ Session allocation logic present
3. ✅ Surgery type mix defined
4. ❌ Still deterministic LOS
5. ❌ Delay discharge not modeled
6. ❌ Entity flow between theatre and ward unclear

**Validation Result:**
- Bed utilization: ~65% (closer but still low)
- Throughput: ~320 surgeries (improving)
- **Verdict: PARTIAL** — scheduling better, but stochastic behavior missing

---

## Iteration 3: Distribution and Delay Modeling

### User Input (Refinement)
```
I have the standard deviations for length of stay:
- Primary hip: mean 4.43 days, SD = 2.95 days
- Primary knee: mean 4.65 days, SD = 2.83 days
- Unicompartmental knee: mean 2.91 days, SD = 2.14 days
- Revision hip: mean 6.91 days, SD = 6.97 days
- Revision knee: mean 7.19 days, SD = 7.60 days

The delayed discharge post-LOS has mean 16.52 days, SD = 15.15 days.
About 7.6% of patients have delayed discharge.

These are normally distributed (truncated at 0).
```

### Expected MCP-DES Response
**Template Enhancement:**
```python
class WardBedsWithDelays(Composite):
    """
    Ward beds with probabilistic length of stay and delayed discharge.
    """
    parameters = {
        "capacity": 40,
        "los_distributions": {
            "p_hip": {"dist": "normal", "mean": 4.43, "sd": 2.95},
            "p_knee": {"dist": "normal", "mean": 4.65, "sd": 2.83},
            ...
        },
        "delay_probability": 0.076,
        "delay_los": {"dist": "normal", "mean": 16.52, "sd": 15.15}
    }
```

**Validation Result:**
- Bed utilization: ~76% (HEP reference: 75-80%) ✅
- Throughput: ~372 surgeries (HEP reference: ~375) ✅
- Average LOS: ~4.8 days (HEP reference: ~4.7) ✅
- **Verdict: PASS** — baseline model validated

---

## Iteration 4: Scenario Testing

### Scenario A: Weekend Working
**User Input:**
```
What if we add Saturday sessions with the same schedule as Friday?
```

**Expected Result:**
- Bed utilization: ~91% (HEP reference: ~90%) ✅
- Throughput: ~448 surgeries (+20%) ✅

### Scenario B: LOS Reduction
**User Input:**
```
What if we reduce all lengths of stay by 20% to match national benchmarks?
```

**Expected Result:**
- Bed utilization: ~61% (HEP reference: ~60%) ✅

### Scenario C: Delay Reduction
**User Input:**
```
What if we reduce delayed discharge by 75% with weekend working?
```

**Expected Result:**
- Bed utilization: ~38% (HEP reference: <40%) ✅

---

## Summary

| Iteration | Templates Created | Key Refinement | Validation |
|-----------|-------------------|----------------|------------|
| 1 | None (used MMcQueue) | Basic queueing | FAIL |
| 2 | FlexibleTheatreSession, SurgerySchedule | Scheduling logic | PARTIAL |
| 3 | WardBedsWithDelays | Distributions, delays | PASS |
| 4 | - | Scenario parameters | PASS |

**Total iterations to valid model: 3**
**Total iterations to validated scenarios: 4**

**Templates created during experiment:**
1. FlexibleTheatreSession — handles 2P_or_1R allocation logic
2. SurgerySchedule — weekly pattern with day/session mapping
3. WardBedsWithDelays — probabilistic LOS with delay modeling

**For Paper Section 5:**
- Emphasize that templates were created dynamically (not pre-built)
- Document the refinement dialogue (user corrections)
- Show validation metrics at each iteration
- Compare final results with published HEP findings

---

## Next Steps

1. ✅ Complete simulated experiment design (this document)
2. ⬜ Run real MCP server experiment
3. ⬜ Compare real vs simulated results
4. ⬜ Write Paper Section 5 based on actual experiment
5. ⬜ Implement validated templates in MCP-DES codebase (post-experiment)
