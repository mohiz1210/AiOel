# Third twist proposal

Abdul Mohiz (534658) | Alyan Khan (534664) | Ammar Hassan (534672)

Status: **Proposed and implemented; instructor approval and uniqueness pending.** This file does not claim that approval has been obtained.

## Paragraph for instructor review

We propose a single express permit for the delivery courier. At the depot the courier receives one permit for the complete delivery route. On any one movement action departing during rush hour, the courier may consume that permit to waive the action's rush-hour surcharge, including a forced wind entry, while still paying the base terrain entry cost for every cell actually entered. Saving the permit for a later, more expensive rush-hour action competes with using it immediately. Waiting cannot consume a permit and the permit cannot be replenished. The search state therefore includes whether the permit remains, and transitions offer distinct normal and permit-consuming actions where a surcharge exists. This changes both the state space and the cost function, and can be disabled until the instructor confirms that the proposal is approved and unique to our group.

## Implementation and evidence

`Rules.express` sets the initial resource to one or zero. Each eligible transition has a normal successor preserving it and an express successor setting it to zero. Route replay records its consumption. The permit never removes base entry costs, so the heuristic proof still applies. Tests check optional use, consumption, and inability to reuse it. The rule ablation compares optional rush-hour variants with and without the permit. Default `instance/rules.json` disables both options.

Instructor decision: not supplied. No approval date, signature, or originality guarantee has been invented.
