"""Simulations for CARCUX Paper 1's four contributions (protocol: research/j24/PROTOCOL.md,
Amendment 1).

Everything here runs on made-up claims whose truth, copy links and reading mistakes are
known. No J24 article, label or verdict is read, and no language model is called. The runs
show whether the methods can work; they are not results.

- `c2`: can content and model dependence be told apart when nothing is known in advance, and
  where does that break?
- `c3`: how often does the complete C3 decision rule pass?
- `c4`: is the agent's policy gain stable under other costs, rollout sizes and wrong beliefs?
- `c1`: does the audit's interval cover the truth, with unclear ancestry and human error?
- `joint`: all four together, in scenarios A to F.
"""
