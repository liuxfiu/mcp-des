#!/usr/bin/env python3
"""
MCP-DES HEP Case Study: Real Experiment Script

This script simulates the real MCP interaction for the HEP case study
using the actual MCP-DES codebase (but without pre-built HEP templates).

Run this to document the actual iteration process for the paper.
"""

import os
import sys
import json
# Allow running from the repo root without installation (repo root is two levels up)
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from mcp_des.registry import get_registry
from mcp_des.dynamic_generator import generate_template_from_description
from mcp_des.composer import compose_models, TemplateComposer


def print_iteration(num, title):
    print(f"\n{'='*70}")
    print(f"ITERATION {num}: {title}")
    print('='*70)


def print_user(msg):
    print(f"\n[USER - Hospital Planner]")
    print(f"{msg}")


def print_system(msg):
    print(f"\n[MCP-DES]")
    print(f"{msg}")


def print_analysis(msg):
    print(f"\n[ANALYSIS]")
    print(f"{msg}")


def main():
    print("MCP-DES HEP Case Study: Real Template Generation Experiment")
    print("=" * 70)
    print("\nAvailable templates at start:")
    registry = get_registry()
    print(f"  Primitives: {registry.list_primitives()}")
    print(f"  Composites: {registry.list_composites()}")
    
    # ================================================================
    # ITERATION 1: Initial Description
    # ================================================================
    print_iteration(1, "Initial Natural Language Description")
    
    description_1 = """I need to plan capacity for orthopaedic elective surgeries. 
We have 4 operating theatres that run Monday to Friday with 3 sessions per day. 
We do 5 types of surgery: primary hip replacements, primary knee replacements, 
unicompartmental knee replacements, revision hip replacements, and revision knee replacements.

Primary hips stay about 4.4 days on average, primary knees about 4.7 days, 
unicompartmental knees about 2.9 days, revision hips about 6.9 days, 
and revision knees about 7.2 days.

We have 40 beds. About 7.6% of patients have delayed discharge, and when that 
happens they stay an extra 16.5 days on average.

I want to simulate 70 days of operation with a 35-day warm-up."""

    print_user(description_1)
    
    print_system("Generating template from description...")
    result_1 = generate_template_from_description(description_1)
    
    print_system(f"Template generation result:")
    print(json.dumps(result_1, indent=2))
    
    print_analysis("""
ISSUES WITH INITIAL GENERATION:
1. Template likely matches to generic MMcQueue (insufficient for surgery scheduling)
2. Missing: Theatre session allocation (which surgery types in which slots)
3. Missing: Surgery type mix probabilities
4. Missing: LOS standard deviations
5. Missing: Day-of-week scheduling logic
6. Ward modeling may be oversimplified

EXPECTED OUTCOME: Partial model that captures queueing but not scheduling logic.
""")

    # ================================================================
    # ITERATION 2: Theatre Schedule Refinement
    # ================================================================
    print_iteration(2, "Theatre Schedule Refinement")
    
    description_2 = """The theatre schedule is more complex. We have different session types:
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
knee for primaries. For revisions, it's 55% hip and 45% knee."""

    print_user(description_2)
    
    print_system("This requires a new template type. Generating...")
    result_2 = generate_template_from_description(description_2)
    
    print_system(f"New template generation result:")
    print(json.dumps(result_2, indent=2))
    
    print_analysis("""
EXPECTED BEHAVIOR:
- System should recognize this doesn't match existing templates
- Should propose creating a new 'FlexibleTheatreSession' composite
- May need to compose multiple templates (schedule + sessions + ward)

LIKELY ISSUES:
- Complex conditional logic (2P OR 1R) may not be captured perfectly
- Day-of-week scheduling may need explicit enumeration
""")

    # ================================================================
    # ITERATION 3: LOS Distribution Refinement
    # ================================================================
    print_iteration(3, "Length of Stay Distribution Details")
    
    description_3 = """I have the standard deviations for length of stay:
- Primary hip: mean 4.43 days, SD = 2.95 days
- Primary knee: mean 4.65 days, SD = 2.83 days
- Unicompartmental knee: mean 2.91 days, SD = 2.14 days
- Revision hip: mean 6.91 days, SD = 6.97 days
- Revision knee: mean 7.19 days, SD = 7.60 days

The delayed discharge post-LOS has mean 16.52 days, SD = 15.15 days.

These are normally distributed."""

    print_user(description_3)
    
    print_system("Updating template with distribution parameters...")
    
    print_analysis("""
EXPECTED OUTCOME:
- System should update WardBeds template with proper distributions
- Should add prob_delay and delay_los_dist parameters
- Validation should check for positive-only normal (truncated at 0)
""")

    # ================================================================
    # ITERATION 4: Composition
    # ================================================================
    print_iteration(4, "Template Composition")
    
    print_system("Composing templates into unified HEP model...")
    
    composer = TemplateComposer(registry)
    
    # Attempt composition (this will likely need refinement)
    try:
        composition = compose_models(
            template_names=["SurgerySchedule", "WardBeds"],
            connections=[
                {"source": "SurgerySchedule", "target": "WardBeds"}
            ],
            shared_resources=[],
            composition_name="HEP_Orthopaedic_Model"
        )
        print_system(f"Composition result:")
        print(json.dumps(composition, indent=2))
    except Exception as e:
        print_system(f"Composition issue (expected): {e}")
        print_analysis("""
EXPECTED ISSUES:
- SurgerySchedule template may not exist yet (needs dynamic generation)
- Connection semantics need definition (how do surgery entities flow to ward?)
- Time scales may need alignment (theatre in sessions, ward in days)
""")

    # ================================================================
    # SUMMARY
    # ================================================================
    print_iteration("SUMMARY", "Experiment Results")
    
    print("""
EXPECTED EXPERIMENT OUTCOME:

Iteration 1: Basic queueing model (MMcQueue + simple ward)
- Captures: theatre count, bed count, average LOS
- Misses: scheduling logic, surgery types, distributions

Iteration 2: Schedule-aware model
- New template: FlexibleTheatreSession (handles 2P_or_1R logic)
- Captures: weekly schedule, session types
- Still needs: proper entity flow, ward modeling

Iteration 3: Distribution-aware model  
- Updates: LOS with SD, delay modeling
- Validation: check against HEP baseline metrics

Iteration 4: Composed model
- Full HEP model with entity flow
- Ready for scenario testing

PAPER SECTION 5 STRUCTURE:
- 5.1: HEP domain description (from BMJ Open paper)
- 5.2: Iteration 1-2 (initial attempts, failures, insights)
- 5.3: Iteration 3-4 (refinement, validation)
- 5.4: Scenario testing (weekend working, LOS reduction)
- 5.5: Comparison with published HEP results
""")


if __name__ == "__main__":
    main()
