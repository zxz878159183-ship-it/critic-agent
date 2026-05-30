from typing import List, Literal

from pydantic import BaseModel, Field, model_validator


class ProblemFrame(BaseModel):
    user_goal: str
    inferred_goal: str
    constraints: List[str] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)
    missing_info: List[str] = Field(default_factory=list)


class Critique(BaseModel):
    advantages: List[str]
    disadvantages: List[str]
    hidden_risks: List[str] = Field(default_factory=list)
    strongest_objection: str


class Extensions(BaseModel):
    really_optimizing_for: str
    alternative_framing: str
    counterfactuals: List[str] = Field(default_factory=list)


class SolutionPath(BaseModel):
    label: Literal["conventional", "unconventional"]
    steps: List[str]
    cost_band: str
    time_horizon: str
    why_it_might_work: str
    why_it_might_fail: str


class RecommendedPlan(BaseModel):
    decision: str
    next_7_days: List[str]
    next_30_days: List[str]
    kill_criteria: List[str]
    metrics: List[str]


class Evidence(BaseModel):
    grounded_facts: List[str] = Field(default_factory=list)
    uncertain_points: List[str] = Field(default_factory=list)


class DecisionContract(BaseModel):
    problem_frame: ProblemFrame
    critique: Critique
    extensions: Extensions
    solution_paths: List[SolutionPath]
    recommended_plan: RecommendedPlan
    evidence: Evidence

    @model_validator(mode="after")
    def require_both_solution_path_labels(self) -> "DecisionContract":
        labels = {path.label for path in self.solution_paths}
        if "conventional" not in labels or "unconventional" not in labels:
            raise ValueError('solution_paths must include at least one "conventional" and one "unconventional" path')
        return self
